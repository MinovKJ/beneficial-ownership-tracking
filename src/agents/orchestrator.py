import uuid
import logging
import threading
import itertools
from collections import deque
from typing import List, Dict, Set, Optional, Tuple

import networkx as nx

from src.core.models import (
    Entity,
    EntityType,
    VerificationRequest,
    VerificationResponse,
    EvidenceGrade,
    AuditEntry,
    RelationshipType,
    RiskFlag,
)
from src.agents.crawler import RegistryCrawlerAgent
from src.agents.resolution import EntityResolutionAgent
from src.agents.graph_memory import GraphMemoryAgent
from src.agents.risk_scorer import RiskScoringAgent
from src.agents.guardrails import GuardrailMonitor
from src.config import settings

logger = logging.getLogger(__name__)


class OrchestratorAgent:
    """Coordinates multi-agent traversal, entity resolution, risk scoring, and audit logging."""

    _local = threading.local()

    def __init__(self, storage=None):
        self.guardrail = GuardrailMonitor()
        self.crawler = RegistryCrawlerAgent(guardrail_monitor=self.guardrail)
        self.resolution = EntityResolutionAgent(confidence_threshold=0.85)
        self.risk_scorer = RiskScoringAgent()
        self.storage = storage

    @property
    def audit_log(self) -> List[AuditEntry]:
        if not hasattr(self._local, "audit_log") or self._local.audit_log is None:
            self._local.audit_log = []
        return self._local.audit_log

    @audit_log.setter
    def audit_log(self, val: List[AuditEntry]) -> None:
        self._local.audit_log = val

    @property
    def _current_audit_log_id(self) -> Optional[str]:
        return getattr(self._local, "current_audit_log_id", None)

    @_current_audit_log_id.setter
    def _current_audit_log_id(self, val: Optional[str]) -> None:
        self._local.current_audit_log_id = val

    def _log_action(self, agent: str, action: str, details: Dict) -> None:
        """Appends an event to the immutable session audit log. Incremental flush
        to storage is intentionally omitted to avoid double-write overhead;
        the full audit trail is persisted once by the caller after the investigation completes."""
        entry = AuditEntry(agent=agent, action=action, details=details)
        self.audit_log.append(entry)

    def run_investigation(self, request: VerificationRequest) -> VerificationResponse:
        """Executes a full multi-hop beneficial ownership investigation."""
        investigation_id = f"inv_{uuid.uuid4().hex[:20]}"
        self._current_audit_log_id = f"audit_{investigation_id}"
        self.audit_log.clear()

        self._log_action(
            agent="Orchestrator",
            action="INITIALIZE_INVESTIGATION",
            details={
                "investigation_id": investigation_id,
                "query": request.entity_name,
                "max_depth": request.max_depth,
            },
        )

        runtime_risk_flags: Set[RiskFlag] = set()
        injection_count = 0

        # 1. Search for Seed Entity
        # FIX: enforce read-only boundary on all crawler actions
        self.guardrail.enforce_read_only_boundary("get_entity_search")
        clean_seed_query, seed_injection_flag = self.guardrail.sanitize_text(request.entity_name)
        if seed_injection_flag:
            runtime_risk_flags.add(RiskFlag.PROMPT_INJECTION_DETECTED)
            injection_count += 1
            self._log_action(
                agent="GuardrailMonitor",
                action="INJECTION_DETECTED_SEED_QUERY",
                details={"query": request.entity_name},
            )
            self._log_action(
                agent="GuardrailMonitor",
                action="INJECTION_ATTEMPT_RECORDED",
                details={"attempt_number": injection_count, "target": "seed_query", "query": request.entity_name},
            )

        seed_candidates = self.crawler.search_entity(clean_seed_query, request.jurisdiction)

        if not seed_candidates:
            seed_entity = Entity(
                id=f"ent_{uuid.uuid4().hex[:8]}",
                name=request.entity_name,
                entity_type=EntityType.COMPANY,
                jurisdiction=request.jurisdiction,
            )
        else:
            seed_entity = seed_candidates[0]

        # Initialize Graph Memory with Seed
        graph_memory = GraphMemoryAgent(investigation_id=investigation_id, seed_entity_id=seed_entity.id)
        graph_memory.add_entity(seed_entity)
        canonical_id_map: Dict[str, str] = {seed_entity.id: seed_entity.id}

        self._log_action(
            agent="RegistryCrawler",
            action="SEED_RESOLVED",
            details={"entity_id": seed_entity.id, "name": seed_entity.name},
        )

        # 2. Multi-hop BFS traversal
        # FIX: use deque (O(1) popleft) instead of list.pop(0) (O(n))
        # FIX: track visited *edges* as well as entities to prevent duplicate edges
        #      and handle circular structures correctly
        queue: deque = deque([(seed_entity.id, 0)])
        visited_entities: Set[str] = {seed_entity.id}
        visited_edges: Set[Tuple[str, str, str]] = set()

        max_nodes = getattr(settings, "max_traversal_nodes", 500)
        while queue:
            # High 8: Bound BFS fan-out by node count
            if len(visited_entities) >= max_nodes:
                logger.warning("BFS traversal reached max_traversal_nodes limit (%d). Aborting expansion.", max_nodes)
                self._log_action(
                    agent="Orchestrator",
                    action="TRAVERSAL_NODE_LIMIT_REACHED",
                    details={"limit": max_nodes, "visited_count": len(visited_entities)},
                )
                break

            current_id, depth = queue.popleft()
            if depth >= request.max_depth:
                continue

            # FIX: enforce read-only boundary before every fetch
            self.guardrail.enforce_read_only_boundary("fetch_ownership_links")
            edges = self.crawler.fetch_ownership_links(current_id)

            self._log_action(
                agent="RegistryCrawler",
                action="FETCH_LINKS",
                details={"entity_id": current_id, "links_found": len(edges), "depth": depth},
            )

            for edge in edges:
                # FIX: deduplicate edges by (from, to, relationship) key
                edge_key = (edge.from_entity_id, edge.to_entity_id, edge.relationship.value)
                if edge_key in visited_edges:
                    continue
                visited_edges.add(edge_key)

                parent_id = edge.from_entity_id

                # Resolve or register parent entity
                if parent_id not in visited_entities:
                    parent_entity = self.crawler.get_entity_by_id(parent_id)
                    if not parent_entity:
                        parent_candidates = self.crawler.search_entity(parent_id)
                        if parent_candidates:
                            parent_entity = parent_candidates[0]
                        else:
                            # FIX: use UNKNOWN type instead of guessing from ID string
                            parent_entity = Entity(
                                id=parent_id,
                                name=parent_id.replace("_", " ").title(),
                                entity_type=EntityType.UNKNOWN,
                            )

                    # FIX: pass through guardrail before registering
                    validated_entity_name, injection_flag = self.guardrail.sanitize_text(parent_entity.name)
                    if injection_flag:
                        runtime_risk_flags.add(RiskFlag.PROMPT_INJECTION_DETECTED)
                        injection_count += 1
                        self._log_action(
                            agent="GuardrailMonitor",
                            action="INJECTION_DETECTED_ENTITY_NAME",
                            details={"entity_id": parent_id, "original": parent_entity.name},
                        )
                        self._log_action(
                            agent="GuardrailMonitor",
                            action="INJECTION_ATTEMPT_RECORDED",
                            details={"attempt_number": injection_count, "target": "entity_name", "entity_id": parent_id},
                        )
                        parent_entity = parent_entity.model_copy(update={"name": validated_entity_name})

                    # Fuzzy entity resolution against existing graph nodes (strictly type-checked)
                    match, score = self.resolution.match_canonical(
                        parent_entity.name,
                        graph_memory.list_entities(),
                        candidate_type=parent_entity.entity_type,
                    )

                    if match and match.id != parent_entity.id:
                        # FIX: after merge, queue the *canonical* entity ID, not parent_id
                        # so its outgoing links are still traversed under the right ID
                        self._log_action(
                            agent="EntityResolution",
                            action="ENTITY_MERGE",
                            details={
                                "original": parent_entity.name,
                                "canonical": match.name,
                                "score": score,
                            },
                        )
                        canonical_id_map[parent_id] = match.id
                        canonical_id_map[parent_entity.id] = match.id
                        parent_entity = match
                    else:
                        graph_memory.add_entity(parent_entity)
                        canonical_id_map[parent_id] = parent_entity.id

                    # Enqueue canonical entity only if not already fully queued/visited
                    if parent_entity.id not in visited_entities:
                        queue.append((parent_entity.id, depth + 1))

                    visited_entities.add(parent_id)
                    visited_entities.add(parent_entity.id)

                # High 5: Ensure both from and to endpoint IDs are mapped to canonical IDs
                canonical_from = canonical_id_map.get(edge.from_entity_id, edge.from_entity_id)
                canonical_to = canonical_id_map.get(edge.to_entity_id, edge.to_entity_id)
                if canonical_from == canonical_to:
                    continue
                if canonical_from != edge.from_entity_id or canonical_to != edge.to_entity_id:
                    edge = edge.model_copy(update={"from_entity_id": canonical_from, "to_entity_id": canonical_to})

                # FIX: check add_edge() return value; log audit event on failure
                added = graph_memory.add_edge(edge)
                if not added:
                    self._log_action(
                        agent="GraphMemory",
                        action="EDGE_DROP",
                        details={
                            "from": edge.from_entity_id,
                            "to": edge.to_entity_id,
                            "relationship": edge.relationship.value,
                            "reason": "One or both endpoint entities not registered in graph at time of edge insertion.",
                        },
                    )
                    logger.warning(
                        "Edge dropped: %s -> %s (%s). Entity registration may be out of order.",
                        edge.from_entity_id,
                        edge.to_entity_id,
                        edge.relationship.value,
                    )

        # 3. Export completed graph & construct shared topology graph
        inv_graph = graph_memory.export_graph()

        nx_graph = nx.DiGraph()
        for node in inv_graph.nodes:
            nx_graph.add_node(node.id)
        for e in inv_graph.edges:
            nx_graph.add_edge(e.from_entity_id, e.to_entity_id)

        # 4. Evaluate Topological and Attribute Risk (incorporating runtime guardrail flags & shared graph)
        risk_score, risk_flags = self.risk_scorer.evaluate_graph(
            inv_graph, additional_flags=runtime_risk_flags, nx_graph=nx_graph
        )
        self._log_action(
            agent="RiskScorer",
            action="EVALUATION_COMPLETE",
            details={"risk_score": risk_score, "flags": [f.value for f in risk_flags]},
        )

        # 5. Extract Ultimate Beneficial Owners
        # Edge semantics: from_entity_id = controller/owner, to_entity_id = entity being controlled.
        # So A→B means "A owns/controls B".
        #
        # A true UBO is an individual who:
        #   (a) actively controls at least one entity via BENEFICIAL_OWNER or SHAREHOLDER edge, AND
        #   (b) is NOT themselves the target of a BENEFICIAL_OWNER/SHAREHOLDER edge
        #       from a *corporate or trust* entity (no corporate layer above them).
        #
        # Nominee edges are excluded from (b) — a person being listed as a nominee
        # is not the same as being corporately "owned".

        entity_lookup = {node.id: node for node in inv_graph.nodes}

        # (a) Individuals who control at least one entity
        active_controllers: Set[str] = {
            e.from_entity_id
            for e in inv_graph.edges
            if e.relationship in (RelationshipType.BENEFICIAL_OWNER, RelationshipType.SHAREHOLDER)
            and entity_lookup.get(e.from_entity_id) is not None
            and entity_lookup[e.from_entity_id].entity_type == EntityType.INDIVIDUAL
        }

        # (b) Individuals who are themselves under corporate control
        corp_controlled: Set[str] = {
            e.to_entity_id
            for e in inv_graph.edges
            if e.relationship in (RelationshipType.BENEFICIAL_OWNER, RelationshipType.SHAREHOLDER)
            and entity_lookup.get(e.from_entity_id) is not None
            and entity_lookup[e.from_entity_id].entity_type in (EntityType.COMPANY, EntityType.TRUST)
            and entity_lookup.get(e.to_entity_id) is not None
            and entity_lookup[e.to_entity_id].entity_type == EntityType.INDIVIDUAL
        }

        seed_ancestors: Set[str] = (
            nx.ancestors(nx_graph, seed_entity.id) if nx_graph.has_node(seed_entity.id) else set()
        )

        ubos = [
            entity_lookup[nid]
            for nid in active_controllers
            if nid not in corp_controlled
            and nid != seed_entity.id
            and nid in seed_ancestors
        ]

        # Audit-log any qualified controllers that were excluded because no path exists to seed
        for nid in active_controllers:
            if nid in corp_controlled or nid == seed_entity.id:
                continue
            if nid not in seed_ancestors:
                self._log_action(
                    agent="Orchestrator",
                    action="UBO_CANDIDATE_EXCLUDED",
                    details={
                        "entity_id": nid,
                        "name": entity_lookup.get(nid, Entity(id=nid, name=nid)).name,
                        "reason": "No directed ownership path found from this controller to the seed entity. "
                                  "Graph may be incomplete due to traversal depth cap or entity resolution failure.",
                    },
                )

        # 6. Determine Evidence Grade & Compound Effective Ownership Percentage
        # Edge semantics: from_entity_id (controller) -> to_entity_id (controlled target).
        # Paths flow from ubo.id (source) to seed_entity.id (target).
        # Build lookup of declared edge ownership percentages (as decimal fractions [0.0, 1.0])
        edge_percentages: Dict[Tuple[str, str], float] = {}
        for edge in inv_graph.edges:
            pair = (edge.from_entity_id, edge.to_entity_id)
            fraction = (edge.ownership_percentage / 100.0) if edge.ownership_percentage is not None else 1.0
            if pair not in edge_percentages or fraction > edge_percentages[pair]:
                edge_percentages[pair] = fraction

        critical_chain_edges: Set[Tuple[str, str]] = set()
        enriched_ubos: List[Entity] = []

        for ubo in ubos:
            total_effective_fraction = 0.0
            try:
                paths = list(
                    itertools.islice(
                        nx.all_simple_paths(nx_graph, source=ubo.id, target=seed_entity.id, cutoff=request.max_depth),
                        50,
                    )
                )
                for path in paths:
                    for i in range(len(path) - 1):
                        critical_chain_edges.add((path[i], path[i + 1]))

                    # Calculate compound ownership along this specific path: Product(p_i -> p_{i+1})
                    path_fraction = 1.0
                    for i in range(len(path) - 1):
                        path_fraction *= edge_percentages.get((path[i], path[i + 1]), 1.0)
                    total_effective_fraction += path_fraction
            except (nx.NetworkXError, nx.NodeNotFound):
                pass

            effective_pct = round(min(total_effective_fraction * 100.0, 100.0), 2) if total_effective_fraction > 0 else None
            enriched_ubos.append(ubo.model_copy(update={"effective_ownership_percentage": effective_pct}))

        ubos = enriched_ubos

        overall_grade = EvidenceGrade.EVIDENCE
        if critical_chain_edges:
            # Check critical path edges connecting UBOs to the seed entity
            for edge in inv_graph.edges:
                edge_pair = (edge.from_entity_id, edge.to_entity_id)
                if edge_pair in critical_chain_edges and edge.evidence_grade != EvidenceGrade.EVIDENCE:
                    overall_grade = EvidenceGrade.HYPOTHESIS
                    break
        else:
            # If no confirmed UBO paths exist, any uncited edge in the graph degrades evidence grade
            for edge in inv_graph.edges:
                if edge.evidence_grade != EvidenceGrade.EVIDENCE:
                    overall_grade = EvidenceGrade.HYPOTHESIS
                    break

        if self.storage and self._current_audit_log_id:
            try:
                self.storage.save_audit_trail(self._current_audit_log_id, list(self.audit_log))
            except Exception as exc:
                logger.warning("Failed saving audit trail from investigation runner: %s", exc)

        return VerificationResponse(
            investigation_id=investigation_id,
            seed_entity=seed_entity,
            ownership_graph=inv_graph,
            risk_score=risk_score,
            risk_flags=risk_flags,
            ultimate_beneficial_owners=ubos,
            evidence_grade=overall_grade,
            audit_log_id=f"audit_{investigation_id}",
        )
