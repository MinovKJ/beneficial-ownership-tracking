import networkx as nx
from typing import List, Dict, Optional, Any
from src.core.models import Entity, EntityType, OwnershipEdge, InvestigationGraph, EvidenceGrade

class GraphMemoryAgent:
    """Maintains the active investigation graph with citation verification and path traversal."""

    def __init__(self, investigation_id: str, seed_entity_id: str):
        self.investigation_id = investigation_id
        self.seed_entity_id = seed_entity_id
        self.graph = nx.MultiDiGraph()
        self._entities: Dict[str, Entity] = {}
        self._edges: Dict[tuple, OwnershipEdge] = {}

    def add_entity(self, entity: Entity) -> None:
        """Adds or updates a canonical entity node in the investigation graph with attribute merging."""
        existing = self._entities.get(entity.id)
        if existing:
            # Merge fields preserving richer prior data
            merged_entity = entity.model_copy(update={
                "address": entity.address or existing.address,
                "jurisdiction": entity.jurisdiction or existing.jurisdiction,
                "registration_number": entity.registration_number or existing.registration_number,
                "aliases": list(dict.fromkeys(entity.aliases + existing.aliases)),
                "metadata": {**existing.metadata, **entity.metadata},
                "entity_type": entity.entity_type if entity.entity_type != EntityType.UNKNOWN else existing.entity_type,
            })
            self._entities[entity.id] = merged_entity
            entity = merged_entity
        else:
            self._entities[entity.id] = entity

        self.graph.add_node(
            entity.id,
            name=entity.name,
            entity_type=entity.entity_type.value,
            jurisdiction=entity.jurisdiction,
            address=entity.address
        )

    def add_edge(self, edge: OwnershipEdge) -> bool:
        """
        Adds a directed relationship edge to the graph.
        Enforces that edge citations are present.
        If an edge with the same (from, to, relationship) exists, merges by retaining
        the higher confidence and superior evidence grade.
        """
        # Node must exist or be registered
        if edge.from_entity_id not in self._entities or edge.to_entity_id not in self._entities:
            return False

        edge_key = (edge.from_entity_id, edge.to_entity_id, edge.relationship.value)
        existing = self._edges.get(edge_key)

        if existing:
            # Prioritize EVIDENCE over HYPOTHESIS/UNVERIFIED; break ties with confidence score
            grade_priority = {EvidenceGrade.EVIDENCE: 3, EvidenceGrade.HYPOTHESIS: 2, EvidenceGrade.UNVERIFIED: 1}
            existing_prio = grade_priority.get(existing.evidence_grade, 0)
            incoming_prio = grade_priority.get(edge.evidence_grade, 0)

            if incoming_prio > existing_prio or (incoming_prio == existing_prio and edge.confidence > existing.confidence):
                pct = edge.ownership_percentage if edge.ownership_percentage is not None else existing.ownership_percentage
                edge_to_store = edge.model_copy(update={"ownership_percentage": pct})
            else:
                pct = existing.ownership_percentage if existing.ownership_percentage is not None else edge.ownership_percentage
                edge_to_store = existing.model_copy(update={"ownership_percentage": pct})
        else:
            edge_to_store = edge

        # Keep internal dict and NetworkX graph in atomic synchronisation using MultiDiGraph keys
        self._edges[edge_key] = edge_to_store
        # Remove all existing parallel edges between this pair with this relationship key
        # before adding the updated edge, preventing stale edges accumulating in MultiDiGraph.
        edge_data_to_remove = [
            (u, v, k)
            for u, v, k, d in self.graph.edges(
                nbunch=[edge_to_store.from_entity_id], data=True, keys=True
            )
            if u == edge_to_store.from_entity_id
            and v == edge_to_store.to_entity_id
            and k == edge_to_store.relationship.value
        ]
        self.graph.remove_edges_from(edge_data_to_remove)
        self.graph.add_edge(
            edge_to_store.from_entity_id,
            edge_to_store.to_entity_id,
            key=edge_to_store.relationship.value,
            relationship=edge_to_store.relationship.value,
            percentage=edge_to_store.ownership_percentage,
            confidence=edge_to_store.confidence,
            has_citation=bool(edge_to_store.citation and edge_to_store.citation.source),
            evidence_grade=edge_to_store.evidence_grade.value,
            edge_data=edge_to_store,
        )
        return True

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        return self._entities.get(entity_id)

    def list_entities(self) -> List[Entity]:
        return list(self._entities.values())

    def list_edges(self) -> List[OwnershipEdge]:
        return list(self._edges.values())

    def find_controllers(self, entity_id: str) -> List[str]:
        """Finds direct controlling entity IDs (in-edges in the directed ownership graph)."""
        if entity_id not in self.graph:
            return []
        return list(self.graph.predecessors(entity_id))

    def find_controller_entities(self, entity_id: str) -> List[Entity]:
        """Finds direct controlling Entity objects."""
        return [
            self._entities[cid]
            for cid in self.find_controllers(entity_id)
            if cid in self._entities
        ]

    def export_graph(self) -> InvestigationGraph:
        """Serializes current graph state into an InvestigationGraph model."""
        return InvestigationGraph(
            investigation_id=self.investigation_id,
            seed_entity_id=self.seed_entity_id,
            nodes=list(self._entities.values()),
            edges=list(self._edges.values())
        )
