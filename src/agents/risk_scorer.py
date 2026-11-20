import re
import networkx as nx
from typing import List, Tuple, Set, Optional
from src.core.models import RiskFlag, InvestigationGraph, EntityType
from src.config import settings

# Lazy import to avoid circular dependency — screener is loaded on first evaluate_graph call
_screener = None

def _get_screener():
    global _screener
    if _screener is None:
        try:
            from src.agents.sanctions_screener import SanctionsScreener
            _screener = SanctionsScreener()
        except Exception:
            _screener = None
    return _screener

# Comprehensive PO Box pattern matching English and international variants (French BP, etc.)
PO_BOX_REGEX = re.compile(
    r"\b(p\.?\s*o\.?\s*box|pobox|post\s*office\s*box|b\.?\s*p\.?\b|boite\s*postale)\b",
    re.IGNORECASE,
)

DEFAULT_SECRECY_JURISDICTIONS = {"VG", "PA", "KY", "SC", "BZ", "MH", "VU"}

_JURISDICTION_ALPHA2_MAP = {
    # Secrecy & offshore jurisdictions
    "VGB": "VG", "BRITISH VIRGIN ISLANDS": "VG", "BVI": "VG",
    "PAN": "PA", "PANAMA": "PA",
    "CYM": "KY", "CAYMAN ISLANDS": "KY",
    "SYC": "SC", "SEYCHELLES": "SC",
    "BLZ": "BZ", "BELIZE": "BZ",
    "MHL": "MH", "MARSHALL ISLANDS": "MH",
    "VUT": "VU", "VANUATU": "VU",
    "BMU": "BM", "BERMUDA": "BM",
    "JEY": "JE", "JERSEY": "JE",
    "GGY": "GG", "GUERNSEY": "GG",
    "IMN": "IM", "ISLE OF MAN": "IM",
    "GIB": "GI", "GIBRALTAR": "GI",
    "CYP": "CY", "CYPRUS": "CY",
    "MLT": "MT", "MALTA": "MT",
    "LUX": "LU", "LUXEMBOURG": "LU",
    "CHE": "CH", "SWITZERLAND": "CH",
    "LIE": "LI", "LIECHTENSTEIN": "LI",
    "MCO": "MC", "MONACO": "MC",
    "BHR": "BH", "BAHRAIN": "BH",
    "ARE": "AE", "UNITED ARAB EMIRATES": "AE", "UAE": "AE",
    "SGP": "SG", "SINGAPORE": "SG",
    "HKG": "HK", "HONG KONG": "HK",
    # Major economies & common entities
    "GBR": "GB", "UNITED KINGDOM": "GB", "UK": "GB",
    "USA": "US", "UNITED STATES": "US",
    "DEU": "DE", "GERMANY": "DE",
    "FRA": "FR", "FRANCE": "FR",
    "IRN": "IR", "IRAN": "IR",
    "RUS": "RU", "RUSSIA": "RU",
}


def _normalize_jurisdiction(jur: Optional[str]) -> str:
    if not jur:
        return ""
    cleaned = jur.strip().upper()
    return _JURISDICTION_ALPHA2_MAP.get(cleaned, cleaned if len(cleaned) == 2 else cleaned)


class RiskScoringAgent:
    """Analyzes graph topology and entity attributes to detect financial crime risk patterns."""

    SECRECY_JURISDICTIONS = DEFAULT_SECRECY_JURISDICTIONS

    # Fixed score contribution per flag — applied once regardless of how many nodes trigger it.
    # This prevents score inflation when multiple nodes match the same condition.
    FLAG_WEIGHTS = {
        RiskFlag.CIRCULAR_OWNERSHIP:        0.40,
        RiskFlag.NOMINEE_FACTORY:           0.30,
        RiskFlag.HIGH_RISK_JURISDICTION:    0.20,
        RiskFlag.MASS_REGISTERED_ADDRESS:   0.15,
        RiskFlag.SANCTIONS_MATCH:           0.35,
        RiskFlag.PROMPT_INJECTION_DETECTED: 0.45,
    }

    def __init__(self, secrecy_jurisdictions: Optional[Set[str]] = None):
        if secrecy_jurisdictions is not None:
            self.secrecy_jurisdictions = {j.upper() for j in secrecy_jurisdictions}
        elif hasattr(settings, "secrecy_jurisdictions") and getattr(settings, "secrecy_jurisdictions", None):
            raw = getattr(settings, "secrecy_jurisdictions")
            self.secrecy_jurisdictions = {j.strip().upper() for j in raw.split(",") if j.strip()}
        else:
            self.secrecy_jurisdictions = set(self.SECRECY_JURISDICTIONS)

    def evaluate_graph(
        self,
        inv_graph: InvestigationGraph,
        additional_flags: Optional[Set[RiskFlag]] = None,
        nx_graph: Optional[nx.DiGraph] = None,
    ) -> Tuple[float, List[RiskFlag]]:
        """
        Evaluates the investigation graph for topological and behavioural risk flags.
        Returns: (composite_risk_score [0.0–1.0], stable alphabetically-sorted list of RiskFlags by value)
        """
        flags: Set[RiskFlag] = set(additional_flags or [])

        # Reuse pre-constructed DiGraph if supplied by orchestrator, otherwise build lightweight DiGraph
        if nx_graph is not None:
            g = nx_graph
        else:
            g = nx.DiGraph()
            for node in inv_graph.nodes:
                g.add_node(node.id)
            for edge in inv_graph.edges:
                g.add_edge(edge.from_entity_id, edge.to_entity_id)

        # 1. Circular ownership / layering loops
        # FIX: use nx.is_directed_acyclic_graph() which is O(V + E) via topological sort.
        # nx.simple_cycles() has exponential worst-case complexity on dense graphs.
        try:
            if not nx.is_directed_acyclic_graph(g):
                flags.add(RiskFlag.CIRCULAR_OWNERSHIP)
        except Exception:
            pass

        # 2. Nominee factory detection
        # FIX: flag is set at most once regardless of how many nodes qualify.
        for node in inv_graph.nodes:
            raw_count = node.metadata.get("corporate_director_count", 0)
            try:
                director_count = int(raw_count or 0)
            except (ValueError, TypeError):
                director_count = 0
            if director_count > 50:
                flags.add(RiskFlag.NOMINEE_FACTORY)
                break  # One match is sufficient to flag the investigation

        for node in inv_graph.nodes:
            # Check specifically for incoming nominee/director concentrations or high nominee acting roles
            nominee_or_director_in = sum(
                1 for e in inv_graph.edges
                if e.to_entity_id == node.id and e.relationship.value in ("nominee", "director")
            )
            nominee_acting = sum(
                1 for e in inv_graph.edges
                if e.from_entity_id == node.id and e.relationship.value == "nominee"
            )
            if nominee_or_director_in > 6 or nominee_acting > 6:
                flags.add(RiskFlag.NOMINEE_FACTORY)
                break

        # 3. Secrecy jurisdictions (flag once per investigation, normalized alpha-2)
        for node in inv_graph.nodes:
            norm_jur = _normalize_jurisdiction(node.jurisdiction)
            if norm_jur and norm_jur in self.secrecy_jurisdictions:
                flags.add(RiskFlag.HIGH_RISK_JURISDICTION)
                break

        # 4. Mass-registered P.O. Box addresses (flag once per investigation using robust regex)
        for node in inv_graph.nodes:
            if node.address and PO_BOX_REGEX.search(node.address):
                flags.add(RiskFlag.MASS_REGISTERED_ADDRESS)
                break

        # 5. Sanctions match check — metadata flag (from mock/live data) OR live screener lookup
        screener = _get_screener()
        for node in inv_graph.nodes:
            if node.metadata.get("sanctions_match") or node.metadata.get("is_sanctioned"):
                flags.add(RiskFlag.SANCTIONS_MATCH)
                break
            if screener and node.name:
                try:
                    matched, _source = screener.is_sanctioned(node.name)
                    if matched:
                        node.metadata["sanctions_match"] = True
                        node.metadata["sanctions_source"] = _source
                        flags.add(RiskFlag.SANCTIONS_MATCH)
                        break
                except Exception:
                    pass

        # FIX: Confirmed sanctions match is immediately maximum risk (1.0).
        # Otherwise, composite score is the sum of per-flag weights capped at 1.0.
        if RiskFlag.SANCTIONS_MATCH in flags:
            final_risk_score = 1.0
        else:
            base_score = sum(self.FLAG_WEIGHTS.get(flag, 0.0) for flag in flags)
            final_risk_score = round(min(base_score, 1.0), 2)

        return final_risk_score, sorted(list(flags), key=lambda f: f.value)
