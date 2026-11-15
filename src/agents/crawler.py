from typing import List, Dict, Any, Optional
import uuid
from src.core.models import Entity, EntityType, OwnershipEdge, RelationshipType, Citation, EvidenceGrade
from src.agents.guardrails import GuardrailMonitor

class RegistryCrawlerAgent:
    """Queries corporate registries to retrieve corporate profile and ownership connections."""

    def __init__(self, guardrail_monitor: Optional[GuardrailMonitor] = None):
        self.guardrail = guardrail_monitor or GuardrailMonitor()
        # In-memory mock database of registry filings for deterministic testing & offline evaluation
        self._mock_registry_data = self._init_mock_data()

    def search_entity(self, name: str, jurisdiction: Optional[str] = None) -> List[Entity]:
        """Searches for an entity by name and optional jurisdiction."""
        clean_name, _ = self.guardrail.sanitize_text(name)
        results = []
        normalized_query = clean_name.lower().strip()

        for entity_id, data in self._mock_registry_data.items():
            if normalized_query in data["name"].lower() or any(normalized_query in a.lower() for a in data.get("aliases", [])):
                if not jurisdiction or jurisdiction.upper() == data.get("jurisdiction", "").upper():
                    results.append(Entity(
                        id=entity_id,
                        name=data["name"],
                        entity_type=data["entity_type"],
                        jurisdiction=data.get("jurisdiction"),
                        registration_number=data.get("registration_number"),
                        address=data.get("address"),
                        aliases=data.get("aliases", []),
                        metadata=data.get("metadata", {})
                    ))
        return results

    def get_entity_by_id(self, entity_id: str) -> Optional[Entity]:
        """Fetches an entity record directly by its unique registry ID."""
        data = self._mock_registry_data.get(entity_id)
        if not data:
            return None
        return Entity(
            id=entity_id,
            name=data["name"],
            entity_type=data["entity_type"],
            jurisdiction=data.get("jurisdiction"),
            registration_number=data.get("registration_number"),
            address=data.get("address"),
            aliases=data.get("aliases", []),
            metadata=data.get("metadata", {})
        )

    def fetch_ownership_links(self, entity_id: str) -> List[OwnershipEdge]:
        """Fetches all declared shareholders, directors, and beneficial owners for an entity."""
        edges = []
        data = self._mock_registry_data.get(entity_id)
        if not data:
            return edges

        for link in data.get("links", []):
            sanitized_field, injection_flag = self.guardrail.sanitize_text(link.get("field", "registry_filing"))
            
            citation = Citation(
                source=link.get("source", "Corporate Registry"),
                url=link.get("url"),
                field=sanitized_field,
                document_reference=link.get("document_reference")
            )
            
            edge = OwnershipEdge(
                from_entity_id=link["controller_id"],
                to_entity_id=entity_id,
                relationship=link["relationship"],
                ownership_percentage=link.get("percentage"),
                confidence=link.get("confidence", 0.95),
                citation=citation,
                evidence_grade=EvidenceGrade.EVIDENCE
            )

            # Pass through guardrail verification
            validated_edge = self.guardrail.validate_edge(edge)
            edges.append(validated_edge)

        return edges

    def _init_mock_data(self) -> Dict[str, Any]:
        """Initializes canonical mock datasets mimicking complex offshore shell structures (e.g. Panama Papers)."""
        return {
            "comp_brockville_bvi": {
                "name": "Brockville Corporation Ltd",
                "entity_type": EntityType.COMPANY,
                "jurisdiction": "VG",  # British Virgin Islands
                "registration_number": "BVI-1049281",
                "address": "PO Box 146, Road Town, Tortola, British Virgin Islands",
                "aliases": ["Brockville Corp BVI", "Brockville Holdings"],
                "links": [
                    {
                        "controller_id": "comp_nominee_services_ltd",
                        "relationship": RelationshipType.NOMINEE,
                        "percentage": 0.0,
                        "source": "BVI Financial Services Commission",
                        "url": "https://bvifsc.vg/registry/1049281",
                        "field": "register_of_directors",
                        "document_reference": "DIR-2021-08-01"
                    },
                    {
                        "controller_id": "person_johan_smyth",
                        "relationship": RelationshipType.BENEFICIAL_OWNER,
                        "percentage": 100.0,
                        "source": "ICIJ Offshore Leaks - Panama Papers",
                        "url": "https://offshoreleaks.icij.org/nodes/1049281",
                        "field": "beneficial_owner_disclosure",
                        "document_reference": "PAN-LEAK-99214"
                    }
                ]
            },
            "comp_nominee_services_ltd": {
                "name": "Global Nominee Services Ltd",
                "entity_type": EntityType.COMPANY,
                "jurisdiction": "CY",  # Cyprus
                "registration_number": "HE-49201",
                "address": "12 Esperidon Street, Nicosia, Cyprus",
                "metadata": {"corporate_director_count": 842},  # Indicative of nominee factory
                "links": []
            },
            "person_johan_smyth": {
                "name": "Johan A. Smyth",
                "entity_type": EntityType.INDIVIDUAL,
                "jurisdiction": "GB",
                "aliases": ["John A. Smith", "J. A. Smyth", "Johann Smyth"],
                "links": [
                    {
                        "controller_id": "comp_apex_holdings_mt",
                        "relationship": RelationshipType.SHAREHOLDER,
                        "percentage": 49.0,
                        "source": "Malta Business Registry",
                        "url": "https://registry.mbr.mt/company/C89211",
                        "field": "shareholder_register",
                        "document_reference": "SHR-2022-04-12"
                    }
                ]
            },
            "comp_apex_holdings_mt": {
                "name": "Apex Holdings Malta Ltd",
                "entity_type": EntityType.COMPANY,
                "jurisdiction": "MT",
                "registration_number": "C-89211",
                "address": "Palazzo Marina, Valletta, Malta",
                "links": [
                    {
                        # Creates an intentional circular loop back to Brockville for topology risk testing
                        "controller_id": "comp_brockville_bvi",
                        "relationship": RelationshipType.SHAREHOLDER,
                        "percentage": 51.0,
                        "source": "Malta Business Registry",
                        "url": "https://registry.mbr.mt/company/C89211",
                        "field": "shareholding_breakdown",
                        "document_reference": "SHR-2022-04-12"
                    }
                ]
            }
        }
