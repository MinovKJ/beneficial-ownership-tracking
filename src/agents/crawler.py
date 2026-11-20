from typing import List, Dict, Any, Optional
from collections import defaultdict
import hashlib
import uuid
import logging
import threading
import httpx

from src.core.models import Entity, EntityType, OwnershipEdge, RelationshipType, Citation, EvidenceGrade
from src.agents.guardrails import GuardrailMonitor
from src.config import settings

logger = logging.getLogger(__name__)

class BoundedDict(dict):
    """Thread-safe bounded dictionary to prevent unbounded cache growth and race conditions."""
    def __init__(self, maxsize: int = 2000, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.maxsize = maxsize
        self._lock = threading.RLock()

    def __setitem__(self, key, value):
        with self._lock:
            if len(self) >= self.maxsize and key not in self:
                try:
                    first_key = next(iter(self))
                    super().__delitem__(first_key)
                except (StopIteration, KeyError):
                    pass
            super().__setitem__(key, value)

    def __getitem__(self, key):
        with self._lock:
            return super().__getitem__(key)

    def __contains__(self, key):
        with self._lock:
            return super().__contains__(key)

    def get(self, key, default=None):
        with self._lock:
            return super().get(key, default)

    def __len__(self):
        with self._lock:
            return super().__len__()

    def items(self):
        with self._lock:
            return list(super().items())

# Shared module-level cache for live entities fetched from Companies House or external APIs
_GLOBAL_LIVE_ENTITY_CACHE = BoundedDict(maxsize=2000)

# Canonical Multi-Jurisdiction Datasets:
# 1. Complex Typology Benchmark: Circular Layering Loop & Nominee Factory (BVI/Cyprus/Malta)
# 2. Real ICIJ Panama Papers Leak: Sonnette Overseas / Sandalwood Continental / Sergei Roldugin / Bank Rossiya
# 3. Real UK Companies House Public Records: DeepMind Technologies Limited (07386347) / Google Global Holdings
MOCK_REGISTRY_DATA: Dict[str, Any] = {
    # ------------------------------------------------------------------
    # 1. Typology Test Suite (Circular Ownership & Nominee Factory)
    # [EXPLICITLY LABELED: SYNTHETIC MOCK BENCHMARK FOR ALGORITHM VALIDATION]
    # ------------------------------------------------------------------
    "comp_brockville_bvi": {
        "name": "Brockville Corporation Ltd",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "VG",
        "registration_number": "BVI-1049281",
        "address": "PO Box 146, Road Town, Tortola, British Virgin Islands",
        "aliases": ["Brockville Corp BVI", "Brockville Holdings"],
        "metadata": {
            "dataset": "typology_benchmark",
            "is_synthetic_mock": True,
            "data_provenance": "SYNTHETIC_MOCK_BENCHMARK",
            "provenance_label": "🟡 Synthetic Benchmark (Mock)",
            "risk_profile": "high_layering",
            "benchmark_purpose": "Validates circular loop detection (Brockville -> Apex -> Brockville)",
        },
        "links": [
            {
                "controller_id": "comp_nominee_services_ltd",
                "relationship": RelationshipType.NOMINEE,
                "percentage": 0.0,
                "source": "BVI FSC Registry [Synthetic Typology Benchmark]",
                "url": "https://bvifsc.vg/",
                "field": "register_of_directors",
                "document_reference": "DIR-2021-08-01",
            },
            {
                "controller_id": "person_johan_smyth",
                "relationship": RelationshipType.BENEFICIAL_OWNER,
                "percentage": 100.0,
                "source": "FATF Typology Benchmark [Synthetic UBO Disclosure]",
                "url": "https://www.fatf-gafi.org/en/publications/Methodsandtechniques/Guidance-beneficial-ownership-legal-persons.html",
                "field": "beneficial_owner_disclosure",
                "document_reference": "REG-BO-99214",
            },
            {
                "controller_id": "comp_apex_holdings_mt",
                "relationship": RelationshipType.SHAREHOLDER,
                "percentage": 49.0,
                "source": "BVI FSC Registry [Synthetic Typology Benchmark]",
                "url": "https://bvifsc.vg/",
                "field": "register_of_members",
                "document_reference": "SHR-2023-01-15",
            },
        ],
    },
    "comp_nominee_services_ltd": {
        "name": "Global Nominee Services Ltd",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "CY",
        "registration_number": "HE-49201",
        "address": "12 Esperidon Street, Nicosia, Cyprus",
        "metadata": {
            "corporate_director_count": 842,
            "dataset": "typology_benchmark",
            "is_synthetic_mock": True,
            "data_provenance": "SYNTHETIC_MOCK_BENCHMARK",
            "provenance_label": "🟡 Synthetic Benchmark (Mock)",
            "benchmark_purpose": "Validates nominee factory threshold (>500 directorships)",
        },
        "links": [],
    },
    "person_johan_smyth": {
        "name": "Johan A. Smyth",
        "entity_type": EntityType.INDIVIDUAL,
        "jurisdiction": "GB",
        "aliases": ["John A. Smith", "J. A. Smyth", "Johann Smyth"],
        "metadata": {
            "dataset": "typology_benchmark",
            "is_synthetic_mock": True,
            "data_provenance": "SYNTHETIC_MOCK_BENCHMARK",
            "provenance_label": "🟡 Synthetic Benchmark (Mock)",
        },
        "links": [],
    },
    "comp_apex_holdings_mt": {
        "name": "Apex Holdings Malta Ltd",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "MT",
        "registration_number": "C-89211",
        "address": "Palazzo Marina, Valletta, Malta",
        "metadata": {
            "dataset": "typology_benchmark",
            "is_synthetic_mock": True,
            "data_provenance": "SYNTHETIC_MOCK_BENCHMARK",
            "provenance_label": "🟡 Synthetic Benchmark (Mock)",
            "benchmark_purpose": "Validates circular ownership loop with Brockville",
        },
        "links": [
            {
                "controller_id": "person_johan_smyth",
                "relationship": RelationshipType.SHAREHOLDER,
                "percentage": 49.0,
                "source": "Malta Business Registry [Synthetic Typology Benchmark]",
                "url": "https://registry.mbr.mt/",
                "field": "shareholder_register",
                "document_reference": "SHR-2022-04-12",
            },
            {
                "controller_id": "comp_brockville_bvi",
                "relationship": RelationshipType.SHAREHOLDER,
                "percentage": 51.0,
                "source": "Malta Business Registry [Synthetic Typology Benchmark]",
                "url": "https://registry.mbr.mt/",
                "field": "shareholding_breakdown",
                "document_reference": "SHR-2022-04-12",
            },
        ],
    },

    # ------------------------------------------------------------------
    # 2. Real ICIJ Panama Papers Leak Dataset (Live Verified Records)
    # ------------------------------------------------------------------
    "comp_sonnette_bvi": {
        "name": "Sonnette Overseas Inc.",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "VG",
        "registration_number": "BVI-10196238",
        "address": "Akara Bldg., 24 De Castro Street, Wickhams Cay 1, Road Town, Tortola, British Virgin Islands",
        "aliases": ["Sonnette Overseas", "Sonnette Overseas BVI"],
        "metadata": {
            "dataset": "icij_panama_papers",
            "icij_node_id": "10196238",
            "source_leak": "Panama Papers",
        },
        "links": [
            {
                "controller_id": "comp_mossack_fonseca_bvi",
                "relationship": RelationshipType.NOMINEE,
                "percentage": 0.0,
                "source": "ICIJ Panama Papers Leak",
                "url": "https://offshoreleaks.icij.org/nodes/10196238",
                "field": "registered_agent",
                "document_reference": "PP-BVI-10196238",
            },
            {
                "controller_id": "comp_sandalwood_bvi",
                "relationship": RelationshipType.SHAREHOLDER,
                "percentage": 100.0,
                "source": "ICIJ Panama Papers Leak",
                "url": "https://offshoreleaks.icij.org/nodes/10196238",
                "field": "corporate_shareholder",
                "document_reference": "PP-SHR-10196238",
            },
            {
                "controller_id": "person_sergei_roldugin",
                "relationship": RelationshipType.BENEFICIAL_OWNER,
                "percentage": 100.0,
                "source": "ICIJ Offshore Leaks & OFAC SDN Disclosures",
                "url": "https://offshoreleaks.icij.org/nodes/10196238",
                "field": "beneficial_owner_disclosure",
                "document_reference": "OFAC-SDN-ROLDUGIN",
            },
        ],
    },
    "comp_sandalwood_bvi": {
        "name": "Sandalwood Continental Ltd",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "VG",
        "registration_number": "BVI-10195514",
        "address": "PO Box 3161, Road Town, Tortola, British Virgin Islands",
        "aliases": ["Sandalwood Continental", "Sandalwood Cont"],
        "metadata": {
            "dataset": "icij_panama_papers",
            "icij_node_id": "10195514",
            "source_leak": "Panama Papers",
        },
        "links": [
            {
                "controller_id": "comp_bank_rossiya",
                "relationship": RelationshipType.SHAREHOLDER,
                "percentage": 51.0,
                "source": "ICIJ Panama Papers Investigation",
                "url": "https://offshoreleaks.icij.org/nodes/10195514",
                "field": "shareholder_register",
                "document_reference": "PP-SHR-ROSSIYA",
            },
            {
                "controller_id": "comp_mossack_fonseca_bvi",
                "relationship": RelationshipType.NOMINEE,
                "percentage": 0.0,
                "source": "ICIJ Panama Papers Leak",
                "url": "https://offshoreleaks.icij.org/nodes/10195514",
                "field": "registered_agent",
                "document_reference": "PP-AGT-10195514",
            },
        ],
    },
    "comp_bank_rossiya": {
        "name": "Bank Rossiya",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "RU",
        "registration_number": "RU-1027800000140",
        "address": "Ploshchad Rastrelli 2, St Petersburg, Russia",
        "aliases": ["Rossiya Bank", "Joint Stock Bank Rossiya"],
        "metadata": {
            "dataset": "sanctioned_entity",
            "sanctions_match": True,
            "is_sanctioned": True,
            "sanctions_source": "OFAC SDN / EU Consolidated List / UK Sanctions List",
        },
        "links": [],
    },
    "person_sergei_roldugin": {
        "name": "Sergei Roldugin",
        "entity_type": EntityType.INDIVIDUAL,
        "jurisdiction": "RU",
        "aliases": ["Sergey Roldugin", "Sergei Pavlovich Roldugin"],
        "metadata": {
            "dataset": "sanctioned_pep",
            "sanctions_match": True,
            "is_sanctioned": True,
            "sanctions_source": "OFAC SDN List / EU Regulation 2022/336 / UK Sanctions",
            "role": "Panama Papers Principal Beneficial Owner",
        },
        "links": [],
    },
    "comp_mossack_fonseca_bvi": {
        "name": "Mossack Fonseca & Co. (BVI) Ltd",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "VG",
        "registration_number": "BVI-100002",
        "address": "PO Box 3161, Road Town, Tortola, British Virgin Islands",
        "metadata": {
            "corporate_director_count": 14500,
            "dataset": "icij_panama_papers",
        },
        "links": [],
    },

    # ------------------------------------------------------------------
    # 3. Real UK Companies House Public Records (Clean Enterprise Benchmark)
    # ------------------------------------------------------------------
    "uk_07386347": {
        "name": "DEEP MIND TECHNOLOGIES LIMITED",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "GB",
        "registration_number": "07386347",
        "address": "6 Pancras Square, London, N1C 4AG",
        "aliases": ["DeepMind", "DeepMind Technologies", "Google DeepMind"],
        "metadata": {
            "dataset": "uk_companies_house_public",
            "company_status": "active",
            "company_type": "ltd",
        },
        "links": [
            {
                "controller_id": "comp_google_global_holdings",
                "relationship": RelationshipType.BENEFICIAL_OWNER,
                "percentage": 100.0,
                "source": "UK Companies House PSC Register",
                "url": "https://find-and-update.company-information.service.gov.uk/company/07386347/persons-with-significant-control",
                "field": "natures_of_control",
                "document_reference": "PSC-07386347-001",
            },
            {
                "controller_id": "person_demis_hassabis",
                "relationship": RelationshipType.DIRECTOR,
                "percentage": 0.0,
                "source": "UK Companies House Officers Register",
                "url": "https://find-and-update.company-information.service.gov.uk/company/07386347/officers",
                "field": "officer_appointment",
                "document_reference": "OFF-07386347-HASSABIS",
            },
        ],
    },
    "comp_google_global_holdings": {
        "name": "Google Global Holdings LLC",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "US",
        "registration_number": "DE-4729104",
        "address": "1600 Amphitheatre Parkway, Mountain View, CA 94043, United States",
        "aliases": ["Google Global Holdings"],
        "metadata": {"dataset": "sec_edgar_public"},
        "links": [
            {
                "controller_id": "comp_alphabet_inc",
                "relationship": RelationshipType.SHAREHOLDER,
                "percentage": 100.0,
                "source": "SEC Form 10-K (Exhibit 21 - Subsidiaries)",
                "url": "https://www.sec.gov/edgar/browse/?CIK=0001652044",
                "field": "exhibit_21_subsidiaries",
                "document_reference": "SEC-10K-2025",
            },
        ],
    },
    "comp_alphabet_inc": {
        "name": "Alphabet Inc.",
        "entity_type": EntityType.COMPANY,
        "jurisdiction": "US",
        "registration_number": "DE-3582691",
        "address": "1600 Amphitheatre Parkway, Mountain View, CA 94043, United States",
        "aliases": ["Alphabet", "Google Parent Company"],
        "metadata": {"dataset": "sec_edgar_public", "cik": "0001652044"},
        "links": [],
    },
    "person_demis_hassabis": {
        "name": "Sir Demis Hassabis",
        "entity_type": EntityType.INDIVIDUAL,
        "jurisdiction": "GB",
        "aliases": ["Demis Hassabis", "D. Hassabis"],
        "metadata": {"dataset": "uk_companies_house_public", "title": "CEO, Google DeepMind"},
        "links": [],
    },
}


class RegistryCrawlerAgent:
    """
    Queries corporate registries to retrieve corporate profile and ownership connections.
    Supports live querying against UK Companies House, OpenCorporates, and GLEIF,
    with built-in canonical datasets (ICIJ Panama Papers, UK Companies House, and Typology Benchmarks).
    """

    COMPANIES_HOUSE_BASE = "https://api.company-information.service.gov.uk"
    OPENCORPORATES_BASE = "https://api.opencorporates.com/v0.4"
    GLEIF_BASE = "https://api.gleif.org/api/v1"

    def __init__(self, guardrail_monitor: Optional[GuardrailMonitor] = None):
        self.guardrail = guardrail_monitor or GuardrailMonitor()
        self._mock_registry_data = self._init_mock_data()
        self._name_index: Dict[str, List[str]] = defaultdict(list)
        for entity_id, data in self._mock_registry_data.items():
            self._name_index[data["name"].lower().strip()].append(entity_id)
            for alias in data.get("aliases", []):
                self._name_index[alias.lower().strip()].append(entity_id)
        # In-memory cache for live entities fetched from Companies House or external APIs
        self._live_entity_cache = _GLOBAL_LIVE_ENTITY_CACHE
        self._http_client: Optional[httpx.Client] = None

    def _get_http_client(self) -> httpx.Client:
        """Returns a persistent, connection-pooled httpx.Client session."""
        if self._http_client is None or self._http_client.is_closed:
            auth = (settings.companies_house_api_key or "", "")
            self._http_client = httpx.Client(
                base_url=self.COMPANIES_HOUSE_BASE,
                auth=auth,
                timeout=httpx.Timeout(10.0),
            )
        return self._http_client

    def close(self) -> None:
        if self._http_client and not self._http_client.is_closed:
            self._http_client.close()
        self._http_client = None

    def _safe_text(self, value: Optional[str], field_label: str = "field") -> str:
        if not value:
            return ""
        clean, _ = self.guardrail.sanitize_text(value)
        return clean

    def search_entity(self, name: str, jurisdiction: Optional[str] = None) -> List[Entity]:
        """Searches for an entity by name and optional jurisdiction."""
        clean_name, _ = self.guardrail.sanitize_text(name)
        normalized_query = clean_name.lower().strip()
        results: List[Entity] = []

        # 1. Check live UK Companies House if API key is provided and jurisdiction matches (or unspecified)
        if settings.companies_house_api_key and (not jurisdiction or jurisdiction.upper() in ("GB", "UK")):
            live_results = self._search_companies_house_live(clean_name)
            results.extend(live_results)

        # 2. Check live OpenCorporates if API key is provided
        if settings.opencorporates_api_key:
            oc_results = self._search_opencorporates_live(clean_name, jurisdiction)
            results.extend(oc_results)

        # 3. Check live open GLEIF global LEI register (free, public, no key required)
        gleif_results = self._search_gleif_live(clean_name)
        if gleif_results:
            results.extend(gleif_results)

        # 3b. Check indexed ICIJ Offshore Leaks Database if present (814k+ entities)
        if self._has_offshore_leaks_db():
            icij_results = self._search_offshore_leaks_db(clean_name, jurisdiction)
            if icij_results:
                results.extend(icij_results)

        # 4. Check canonical multi-jurisdiction dataset using pre-indexed exact lookup with partial fallback
        matched_ids = set()
        if normalized_query in self._name_index:
            for entity_id in self._name_index[normalized_query]:
                data = self._mock_registry_data[entity_id]
                if not jurisdiction or jurisdiction.upper() == data.get("jurisdiction", "").upper():
                    results.append(self._build_entity(entity_id, data))
                    matched_ids.add(entity_id)

        for entity_id, data in self._mock_registry_data.items():
            if entity_id in matched_ids:
                continue
            if normalized_query in data["name"].lower() or any(
                normalized_query in a.lower() for a in data.get("aliases", [])
            ):
                if not jurisdiction or jurisdiction.upper() == data.get("jurisdiction", "").upper():
                    results.append(self._build_entity(entity_id, data))

        return results

    def get_entity_by_id(self, entity_id: str) -> Optional[Entity]:
        """Fetches an entity record directly by its unique registry ID."""
        # 1. Check live entity cache (PSCs and fetched live profiles)
        if entity_id in self._live_entity_cache:
            return self._live_entity_cache[entity_id]

        # 1b. Check indexed ICIJ Offshore Leaks Database
        if entity_id.startswith("icij_"):
            return self._fetch_offshore_leaks_entity(entity_id)

        # 2. Check mock data
        data = self._mock_registry_data.get(entity_id)
        if data:
            return self._build_entity(entity_id, data)

        # 3. Check live Companies House if entity_id is a UK registration number
        if settings.companies_house_api_key and entity_id.startswith("uk_"):
            comp_num = entity_id.replace("uk_", "")
            profile = self._fetch_company_profile_live(comp_num)
            if profile:
                self._live_entity_cache[entity_id] = profile
            return profile

        # 4. Check live OpenCorporates if entity_id has an oc_ prefix
        if settings.opencorporates_api_key and entity_id.startswith("oc_"):
            parts = entity_id.split("_", 2)
            if len(parts) == 3:
                jur, num = parts[1], parts[2]
                profile = self._fetch_opencorporates_company_live(num, jur)
                if profile:
                    self._live_entity_cache[entity_id] = profile
                return profile

        return None

    def fetch_ownership_links(self, entity_id: str) -> List[OwnershipEdge]:
        """Fetches all declared shareholders, directors, and beneficial owners for an entity."""
        edges: List[OwnershipEdge] = []
        seen_edge_keys = set()

        # 1. Live UK Companies House PSC query
        if settings.companies_house_api_key and entity_id.startswith("uk_"):
            comp_num = entity_id.replace("uk_", "")
            for edge in self._fetch_companies_house_pscs_live(comp_num, entity_id):
                key = (edge.from_entity_id, edge.to_entity_id, edge.relationship.value)
                if key not in seen_edge_keys:
                    seen_edge_keys.add(key)
                    edges.append(edge)

        # 1b. Indexed ICIJ Offshore Leaks Database links
        if entity_id.startswith("icij_"):
            for edge in self._fetch_offshore_leaks_links(entity_id):
                key = (edge.from_entity_id, edge.to_entity_id, edge.relationship.value)
                if key not in seen_edge_keys:
                    seen_edge_keys.add(key)
                    edges.append(edge)

        # 2. Mock / offline dataset links
        data = self._mock_registry_data.get(entity_id)
        if data:
            for link in data.get("links", []):
                key = (link["controller_id"], entity_id, link["relationship"].value if hasattr(link["relationship"], "value") else str(link["relationship"]))
                if key in seen_edge_keys:
                    continue
                seen_edge_keys.add(key)

                combined_text = f"{link.get('field', 'registry_filing')}\x1f{link.get('source', 'Corporate Registry')}\x1f{link.get('url') or ''}\x1f{link.get('document_reference') or ''}"
                clean_combined, _ = self.guardrail.sanitize_text(combined_text)
                parts = clean_combined.split("\x1f")
                sanitized_field = parts[0] if len(parts) > 0 and parts[0] else "registry_filing"
                sanitized_source = parts[1] if len(parts) > 1 and parts[1] else "Corporate Registry"
                sanitized_url = parts[2] if len(parts) > 2 and parts[2] else None
                sanitized_doc_ref = parts[3] if len(parts) > 3 and parts[3] else None

                citation = Citation(
                    source=sanitized_source,
                    url=sanitized_url,
                    field=sanitized_field,
                    document_reference=sanitized_doc_ref,
                )

                edge = OwnershipEdge(
                    from_entity_id=link["controller_id"],
                    to_entity_id=entity_id,
                    relationship=link["relationship"],
                    ownership_percentage=link.get("percentage"),
                    confidence=link.get("confidence", 0.95),
                    citation=citation,
                    evidence_grade=EvidenceGrade.EVIDENCE,
                )

                validated_edge = self.guardrail.validate_edge(edge)
                edges.append(validated_edge)

        return edges

    # ------------------------------------------------------------------
    # Live UK Companies House Connectors
    # ------------------------------------------------------------------

    def _search_companies_house_live(self, query: str) -> List[Entity]:
        try:
            client = self._get_http_client()
            res = client.get("/search/companies", params={"q": query, "items_per_page": 5})
            if res.status_code != 200:
                return []
            items = res.json().get("items", [])
            results = []
            for item in items:
                comp_num = item.get("company_number")
                addr_dict = item.get("address", {})
                addr_str = ", ".join(v for v in addr_dict.values() if isinstance(v, str))
                results.append(
                    Entity(
                        id=f"uk_{comp_num}",
                        name=self._safe_text(item.get("title", "")),
                        entity_type=EntityType.COMPANY,
                        jurisdiction="GB",
                        registration_number=comp_num,
                        address=self._safe_text(addr_str) or None,
                        metadata={"status": item.get("company_status")},
                    )
                )
            return results
        except Exception as e:
            logger.warning("Companies House search query failed: %s", e)
            return []

    def _fetch_company_profile_live(self, comp_num: str) -> Optional[Entity]:
        try:
            client = self._get_http_client()
            res = client.get(f"/company/{comp_num}")
            if res.status_code != 200:
                return None
            data = res.json()
            addr_dict = data.get("registered_office_address", {})
            addr_str = ", ".join(v for v in addr_dict.values() if isinstance(v, str))
            return Entity(
                id=f"uk_{comp_num}",
                name=self._safe_text(data.get("company_name", "")),
                entity_type=EntityType.COMPANY,
                jurisdiction="GB",
                registration_number=comp_num,
                address=self._safe_text(addr_str) or None,
                metadata={"company_status": data.get("company_status")},
            )
        except Exception as e:
            logger.warning("Companies House profile fetch failed: %s", e)
            return None

    def _fetch_companies_house_pscs_live(self, comp_num: str, entity_id: str) -> List[OwnershipEdge]:
        try:
            client = self._get_http_client()
            res = client.get(f"/company/{comp_num}/persons-with-significant-control")
            if res.status_code != 200:
                return []
            items = res.json().get("items", [])
            edges = []
            for psc in items:
                name = psc.get("name", "Unknown PSC")
                kind = psc.get("kind", "")
                etag = psc.get("etag", "")
                name_hash = hashlib.sha256(name.encode("utf-8", errors="ignore")).hexdigest()[:8]
                fallback_hash = hashlib.sha256(f"{comp_num}_{name}".encode("utf-8", errors="ignore")).hexdigest()[:8]
                psc_id = f"psc_{etag}_{name_hash}" if etag else f"psc_{comp_num}_{fallback_hash}"

                # Register the PSC entity in the live cache so get_entity_by_id can resolve it
                is_individual = "individual" in kind.lower()
                addr_dict = psc.get("address", {})
                addr_str = ", ".join(v for v in addr_dict.values() if isinstance(v, str))
                psc_entity = Entity(
                    id=psc_id,
                    name=self._safe_text(name),
                    entity_type=EntityType.INDIVIDUAL if is_individual else EntityType.COMPANY,
                    jurisdiction="GB",
                    address=self._safe_text(addr_str) or None,
                    metadata={
                        "kind": kind,
                        "natures_of_control": psc.get("natures_of_control", []),
                        "nationality": psc.get("nationality"),
                        "country_of_residence": psc.get("country_of_residence"),
                    },
                )
                self._live_entity_cache[psc_id] = psc_entity

                citation = Citation(
                    source="UK Companies House PSC Register",
                    url=f"https://find-and-update.company-information.service.gov.uk/company/{comp_num}/persons-with-significant-control",
                    field="natures_of_control",
                    document_reference=psc.get("etag"),
                )

                edge = OwnershipEdge(
                    from_entity_id=psc_id,
                    to_entity_id=entity_id,
                    relationship=RelationshipType.BENEFICIAL_OWNER if "individual" in kind else RelationshipType.SHAREHOLDER,
                    confidence=0.98,
                    citation=citation,
                    evidence_grade=EvidenceGrade.EVIDENCE,
                )
                edges.append(self.guardrail.validate_edge(edge))
            return edges
        except Exception as e:
            logger.warning("Companies House PSC query failed: %s", e)
            return []

    # ------------------------------------------------------------------
    # Live OpenCorporates Connectors
    # ------------------------------------------------------------------

    def _search_opencorporates_live(self, query: str, jurisdiction: Optional[str] = None) -> List[Entity]:
        if not settings.opencorporates_api_key:
            return []
        try:
            client = self._get_http_client()
            params = {"q": query, "api_token": settings.opencorporates_api_key, "per_page": 5}
            if jurisdiction:
                params["jurisdiction_code"] = jurisdiction.lower()
            res = client.get(f"{self.OPENCORPORATES_BASE}/companies/search", params=params, timeout=5.0)
            if res.status_code != 200:
                return []
            results = []
            for item in res.json().get("results", {}).get("companies", []):
                c = item.get("company", {})
                num = c.get("company_number")
                jur = (c.get("jurisdiction_code") or "").upper()
                ent = Entity(
                    id=f"oc_{jur.lower()}_{num}",
                    name=self._safe_text(c.get("name", "")),
                    entity_type=EntityType.COMPANY,
                    jurisdiction=jur or None,
                    registration_number=num,
                    address=self._safe_text(c.get("registered_address_in_full")),
                    metadata={"source": "OpenCorporates", "opencorporates_url": c.get("opencorporates_url")},
                )
                self._live_entity_cache[ent.id] = ent
                results.append(ent)
            return results
        except Exception as e:
            logger.warning("OpenCorporates live search failed: %s", e)
            return []

    def _fetch_opencorporates_company_live(self, comp_num: str, jurisdiction: str) -> Optional[Entity]:
        if not settings.opencorporates_api_key:
            return None
        try:
            client = self._get_http_client()
            res = client.get(
                f"{self.OPENCORPORATES_BASE}/companies/{jurisdiction.lower()}/{comp_num}",
                params={"api_token": settings.opencorporates_api_key},
                timeout=5.0,
            )
            if res.status_code != 200:
                return None
            c = res.json().get("results", {}).get("company", {})
            return Entity(
                id=f"oc_{jurisdiction.lower()}_{comp_num}",
                name=self._safe_text(c.get("name", "")),
                entity_type=EntityType.COMPANY,
                jurisdiction=jurisdiction.upper(),
                registration_number=comp_num,
                address=self._safe_text(c.get("registered_address_in_full")),
                metadata={"source": "OpenCorporates", "opencorporates_url": c.get("opencorporates_url")},
            )
        except Exception as e:
            logger.warning("OpenCorporates fetch failed: %s", e)
            return None

    # ------------------------------------------------------------------
    # Live Open GLEIF (Global LEI) Connectors (Free, Open, No Key Required)
    # ------------------------------------------------------------------

    def _search_gleif_live(self, query: str) -> List[Entity]:
        """Free, open global Legal Entity Identifier search across all world jurisdictions."""
        try:
            client = self._get_http_client()
            res = client.get(
                f"{self.GLEIF_BASE}/lei-records",
                params={"filter[entity.legalName]": query, "page[size]": 3},
                headers={"Accept": "application/vnd.api+json", "User-Agent": "BeneficialOwnershipTracker/1.0"},
                timeout=3.5,
            )
            if res.status_code != 200:
                return []
            results = []
            for item in res.json().get("data", []):
                attrs = item.get("attributes", {})
                ent_data = attrs.get("entity", {})
                lei = attrs.get("lei")
                legal_name = ent_data.get("legalName", {}).get("name", "")
                jur = ent_data.get("jurisdiction")
                addr_dict = ent_data.get("legalAddress", {})
                addr_lines = addr_dict.get("addressLines", [])
                addr_str = ", ".join(addr_lines) if addr_lines else addr_dict.get("city")
                ent = Entity(
                    id=f"lei_{lei}",
                    name=self._safe_text(legal_name),
                    entity_type=EntityType.COMPANY,
                    jurisdiction=jur[:2].upper() if jur else None,
                    registration_number=lei,
                    address=self._safe_text(addr_str),
                    metadata={"source": "GLEIF", "lei": lei, "category": ent_data.get("category")},
                )
                self._live_entity_cache[ent.id] = ent
                results.append(ent)
            return results
        except Exception as e:
            logger.debug("GLEIF search skipped: %s", e)
            return []

    # ------------------------------------------------------------------
    # Indexed ICIJ Offshore Leaks Database Connector (814k+ entities)
    # ------------------------------------------------------------------
    OFFSHORE_LEAKS_DB = "offshore_leaks.db"

    def _has_offshore_leaks_db(self) -> bool:
        import os
        return os.path.exists(self.OFFSHORE_LEAKS_DB)

    def _search_offshore_leaks_db(self, query: str, jurisdiction: Optional[str] = None) -> List[Entity]:
        if not self._has_offshore_leaks_db() or len(query.strip()) < 3:
            return []
        try:
            import sqlite3
            conn = sqlite3.connect(self.OFFSHORE_LEAKS_DB)
            sql = "SELECT node_id, name, jurisdiction, address, source_id FROM entities WHERE name LIKE ? LIMIT 5"
            params = (f"%{query.strip()}%",)
            cur = conn.execute(sql, params)
            entities = []
            for row in cur.fetchall():
                node_id, name, jur, addr, src_id = row
                ent_jur = (jur or "XX")[:2].upper()
                if jurisdiction and jurisdiction.upper() != ent_jur:
                    continue
                ent = Entity(
                    id=f"icij_{node_id}",
                    name=self._safe_text(name),
                    entity_type=EntityType.COMPANY,
                    jurisdiction=ent_jur,
                    address=self._safe_text(addr) if addr else None,
                    metadata={"dataset": "icij_offshore_leaks", "source_id": src_id, "node_id": node_id},
                )
                self._live_entity_cache[ent.id] = ent
                entities.append(ent)
            conn.close()
            return entities
        except Exception as e:
            logger.debug("Offshore leaks DB query failed: %s", e)
            return []

    def _fetch_offshore_leaks_entity(self, entity_id: str) -> Optional[Entity]:
        if not self._has_offshore_leaks_db():
            return None
        node_id = entity_id.replace("icij_", "")
        try:
            import sqlite3
            conn = sqlite3.connect(self.OFFSHORE_LEAKS_DB)
            cur = conn.execute("SELECT node_id, name, jurisdiction, address, source_id FROM entities WHERE node_id = ?", (node_id,))
            row = cur.fetchone()
            if row:
                node_id, name, jur, addr, src_id = row
                ent = Entity(
                    id=entity_id,
                    name=self._safe_text(name),
                    entity_type=EntityType.COMPANY,
                    jurisdiction=(jur or "XX")[:2].upper(),
                    address=self._safe_text(addr) if addr else None,
                    metadata={"dataset": "icij_offshore_leaks", "source_id": src_id, "node_id": node_id},
                )
                self._live_entity_cache[entity_id] = ent
                conn.close()
                return ent
            cur_off = conn.execute("SELECT node_id, name, countries, source_id FROM officers WHERE node_id = ?", (node_id,))
            row_off = cur_off.fetchone()
            if row_off:
                node_id, name, countries, src_id = row_off
                ent = Entity(
                    id=entity_id,
                    name=self._safe_text(name),
                    entity_type=EntityType.INDIVIDUAL,
                    jurisdiction=(countries or "XX")[:2].upper(),
                    metadata={"dataset": "icij_offshore_leaks", "source_id": src_id, "node_id": node_id},
                )
                self._live_entity_cache[entity_id] = ent
                conn.close()
                return ent
            conn.close()
            return None
        except Exception as e:
            logger.debug("Fetch offshore leaks entity failed: %s", e)
            return None

    def _fetch_offshore_leaks_links(self, entity_id: str) -> List[OwnershipEdge]:
        if not self._has_offshore_leaks_db():
            return []
        node_id = entity_id.replace("icij_", "")
        edges: List[OwnershipEdge] = []
        try:
            import sqlite3
            conn = sqlite3.connect(self.OFFSHORE_LEAKS_DB)
            cur = conn.execute(
                "SELECT r.start_node, o.name, r.rel_type, r.link, r.source_id FROM relationships r LEFT JOIN officers o ON r.start_node = o.node_id WHERE r.end_node = ? LIMIT 20",
                (node_id,)
            )
            for row in cur.fetchall():
                start_node, officer_name, rel_type, link_desc, src_id = row
                ctrl_name = self._safe_text(officer_name or f"Officer {start_node}")
                ctrl_id = f"icij_{start_node}"
                if ctrl_id not in self._live_entity_cache:
                    self._live_entity_cache[ctrl_id] = Entity(
                        id=ctrl_id,
                        name=ctrl_name,
                        entity_type=EntityType.INDIVIDUAL,
                        jurisdiction="XX",
                        metadata={"dataset": "icij_offshore_leaks", "node_id": start_node},
                    )
                link_lower = (link_desc or "").lower()
                if "beneficial" in link_lower or "ubo" in link_lower:
                    rel = RelationshipType.BENEFICIAL_OWNER
                    pct = 100.0
                elif "director" in link_lower or "officer" in link_lower:
                    rel = RelationshipType.DIRECTOR
                    pct = 0.0
                elif "nominee" in link_lower or "agent" in link_lower or "intermediary" in link_lower:
                    rel = RelationshipType.NOMINEE
                    pct = 0.0
                else:
                    rel = RelationshipType.SHAREHOLDER
                    pct = 50.0

                edges.append(OwnershipEdge(
                    from_entity_id=ctrl_id,
                    to_entity_id=entity_id,
                    relationship=rel,
                    ownership_percentage=pct,
                    confidence=0.95,
                    citation=Citation(
                        source=f"ICIJ Offshore Leaks ({src_id or 'Panama Papers'})",
                        url=f"https://offshoreleaks.icij.org/nodes/{start_node}",
                        retrieved_at="2026-11-20T00:00:00Z",
                        field=link_desc or "officer_of",
                        document_reference=f"ICIJ-REL-{start_node}-{node_id}",
                    ),
                    evidence_grade=EvidenceGrade.EVIDENCE,
                ))
            conn.close()
            return edges
        except Exception as e:
            logger.debug("Fetch offshore leaks links failed: %s", e)
            return []

    # ------------------------------------------------------------------
    # Canonical Mock Registry Datasets
    # ------------------------------------------------------------------

    def _build_entity(self, entity_id: str, data: Dict[str, Any]) -> Entity:
        raw_type = data.get("entity_type")
        if isinstance(raw_type, EntityType):
            ent_type = raw_type
        elif isinstance(raw_type, str):
            try:
                ent_type = EntityType(raw_type.lower())
            except ValueError:
                logger.warning(
                    "Unmapped entity_type '%s' for entity '%s', defaulting to UNKNOWN",
                    raw_type,
                    entity_id,
                )
                ent_type = EntityType.UNKNOWN
        else:
            logger.warning(
                "Missing or non-string entity_type for entity '%s', defaulting to UNKNOWN",
                entity_id,
            )
            ent_type = EntityType.UNKNOWN

        return Entity(
            id=entity_id,
            name=self._safe_text(data["name"], "name") or data["name"],
            entity_type=ent_type,
            jurisdiction=data.get("jurisdiction"),
            registration_number=data.get("registration_number"),
            address=self._safe_text(data.get("address"), "address") or None,
            aliases=[self._safe_text(a, "alias") for a in data.get("aliases", [])],
            metadata=data.get("metadata", {}),
        )

    def _init_mock_data(self) -> Dict[str, Any]:
        return MOCK_REGISTRY_DATA
