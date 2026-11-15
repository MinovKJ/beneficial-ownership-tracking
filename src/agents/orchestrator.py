import uuid
from typing import List, Dict, Set, Optional
from src.core.models import (
    Entity,
    EntityType,
    VerificationRequest,
    VerificationResponse,
    EvidenceGrade,
    AuditEntry,
    RelationshipType
)
from src.agents.crawler import RegistryCrawlerAgent
from src.agents.resolution import EntityResolutionAgent
from src.agents.graph_memory import GraphMemoryAgent
from src.agents.risk_scorer import RiskScoringAgent
from src.agents.guardrails import GuardrailMonitor

class OrchestratorAgent:
    """Coordinates multi-agent traversal, entity resolution, risk scoring, and audit logging."""

    def __init__(self):
        self.guardrail = GuardrailMonitor()
        self.crawler = RegistryCrawlerAgent(guardrail_monitor=self.guardrail)
        self.resolution = EntityResolutionAgent(confidence_threshold=0.85)
        self.risk_scorer = RiskScoringAgent()
        self.audit_log: List[AuditEntry] = []

    def _log_action(self, agent: str, action: str, details: Dict) -> None:
        """Appends an event to the immutable session audit log."""
        self.audit_log.append(AuditEntry(agent=agent, action=action, details=details))

    def run_investigation(self, request: VerificationRequest) -> VerificationResponse:
        """Executes a full multi-hop beneficial ownership investigation."""
        investigation_id = f"inv_{uuid.uuid4().hex[:12]}"
        
        self._log_action(
            agent="Orchestrator",
            action="INITIALIZE_INVESTIGATION",
            details={"investigation_id": investigation_id, "query": request.entity_name, "max_depth": request.max_depth}
        )

        # 1. Search for Seed Entity
        seed_candidates = self.crawler.search_entity(request.entity_name, request.jurisdiction)
        if not seed_candidates:
            # Create a default seed placeholder if not found in mock/live registry
            seed_entity = Entity(
                id=f"ent_{uuid.uuid4().hex[:8]}",
                name=request.entity_name,
                entity_type=EntityType.COMPANY,
                jurisdiction=request.jurisdiction
            )
        else:
            seed_entity = seed_candidates[0]

        # Initialize Graph Memory with Seed
        graph_memory = GraphMemoryAgent(investigation_id=investigation_id, seed_entity_id=seed_entity.id)
        graph_memory.add_entity(seed_entity)

        self._log_action(
            agent="RegistryCrawler",
            action="SEED_RESOLVED",
            details={"entity_id": seed_entity.id, "name": seed_entity.name}
        )

        # 2. Multi-hop traversal queue: (entity_id, current_depth)
        queue: List[tuple] = [(seed_entity.id, 0)]
        visited_entities: Set[str] = {seed_entity.id}

        while queue:
            current_id, depth = queue.pop(0)
            if depth >= request.max_depth:
                continue

            # Fetch controlling edges for current entity
            edges = self.crawler.fetch_ownership_links(current_id)
            self._log_action(
                agent="RegistryCrawler",
                action="FETCH_LINKS",
                details={"entity_id": current_id, "links_found": len(edges), "depth": depth}
            )

            for edge in edges:
                parent_id = edge.from_entity_id

                # Resolve or register parent entity in memory
                if parent_id not in visited_entities:
                    parent_entity = self.crawler.get_entity_by_id(parent_id)
                    if not parent_entity:
                        parent_candidates = self.crawler.search_entity(parent_id)
                        if parent_candidates:
                            parent_entity = parent_candidates[0]
                        else:
                            parent_entity = Entity(
                                id=parent_id,
                                name=parent_id.replace("_", " ").title(),
                                entity_type=EntityType.INDIVIDUAL if "person" in parent_id else EntityType.COMPANY
                            )

                    # Fuzzy entity resolution check against existing nodes
                    match, score = self.resolution.match_canonical(parent_entity.name, graph_memory.list_entities())
                    if match and match.id != parent_entity.id:
                        self._log_action(
                            agent="EntityResolution",
                            action="ENTITY_MERGE",
                            details={"original": parent_entity.name, "canonical": match.name, "score": score}
                        )
                        parent_entity = match
                    else:
                        graph_memory.add_entity(parent_entity)

                    visited_entities.add(parent_id)
                    queue.append((parent_id, depth + 1))

                # Add edge with citation check
                graph_memory.add_edge(edge)

        # 3. Export completed graph
        inv_graph = graph_memory.export_graph()

        # 4. Evaluate Topological and Attribute Risk
        risk_score, risk_flags = self.risk_scorer.evaluate_graph(inv_graph)
        self._log_action(
            agent="RiskScorer",
            action="EVALUATION_COMPLETE",
            details={"risk_score": risk_score, "flags": [f.value for f in risk_flags]}
        )

        # 5. Extract Ultimate Beneficial Owners (Natural persons or top-level controllers)
        ubos = [
            node for node in inv_graph.nodes
            if node.entity_type == EntityType.INDIVIDUAL and node.id != seed_entity.id
        ]

        # 6. Determine Evidence Grade
        overall_grade = EvidenceGrade.EVIDENCE
        for edge in inv_graph.edges:
            if edge.evidence_grade != EvidenceGrade.EVIDENCE:
                overall_grade = EvidenceGrade.HYPOTHESIS
                break

        return VerificationResponse(
            investigation_id=investigation_id,
            seed_entity=seed_entity,
            ownership_graph=inv_graph,
            risk_score=risk_score,
            risk_flags=risk_flags,
            ultimate_beneficial_owners=ubos,
            evidence_grade=overall_grade,
            audit_log_id=f"audit_{investigation_id}"
        )
