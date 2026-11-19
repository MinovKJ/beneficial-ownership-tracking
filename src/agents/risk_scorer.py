import networkx as nx
from typing import List, Tuple, Set, Optional
from src.core.models import RiskFlag, InvestigationGraph, EntityType


class RiskScoringAgent:
    """Analyzes graph topology and entity attributes to detect financial crime risk patterns."""

    SECRECY_JURISDICTIONS = {"VG", "PA", "KY", "SC", "BZ", "MH", "VU"}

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

    def evaluate_graph(
        self,
        inv_graph: InvestigationGraph,
        additional_flags: Optional[Set[RiskFlag]] = None,
    ) -> Tuple[float, List[RiskFlag]]:
        """
        Evaluates the investigation graph for topological and behavioural risk flags.
        Returns: (composite_risk_score [0.0–1.0], sorted list of RiskFlags)
        """
        flags: Set[RiskFlag] = set(additional_flags or [])

        # Build a lightweight NetworkX DiGraph for topology checks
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
        # Previously each qualifying node added 0.25–0.30 to the score, allowing
        # arbitrary inflation before the min() cap masked the true signal.
        for node in inv_graph.nodes:
            director_count = node.metadata.get("corporate_director_count", 0)
            if director_count > 50:
                flags.add(RiskFlag.NOMINEE_FACTORY)
                break  # One match is sufficient to flag the investigation

        for node in inv_graph.nodes:
            if g.has_node(node.id) and g.degree(node.id) > 6:
                flags.add(RiskFlag.NOMINEE_FACTORY)
                break  # Same: flag once, do not loop-accumulate score

        # 3. Secrecy jurisdictions (flag once per investigation)
        for node in inv_graph.nodes:
            if node.jurisdiction and node.jurisdiction.upper() in self.SECRECY_JURISDICTIONS:
                flags.add(RiskFlag.HIGH_RISK_JURISDICTION)
                break

        # 4. Mass-registered P.O. Box addresses (flag once per investigation)
        for node in inv_graph.nodes:
            if node.address and ("po box" in node.address.lower() or "p.o. box" in node.address.lower()):
                flags.add(RiskFlag.MASS_REGISTERED_ADDRESS)
                break

        # FIX: Composite score is the sum of per-flag weights — each flag contributes
        # exactly once. No node-loop accumulation. Result is capped at 1.0.
        base_score = sum(self.FLAG_WEIGHTS.get(flag, 0.0) for flag in flags)
        final_risk_score = round(min(base_score, 1.0), 2)

        return final_risk_score, sorted(list(flags))
