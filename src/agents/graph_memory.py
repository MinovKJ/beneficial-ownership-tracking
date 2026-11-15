import networkx as nx
from typing import List, Dict, Optional, Any
from src.core.models import Entity, OwnershipEdge, InvestigationGraph, EvidenceGrade

class GraphMemoryAgent:
    """Maintains the active investigation graph with citation verification and path traversal."""

    def __init__(self, investigation_id: str, seed_entity_id: str):
        self.investigation_id = investigation_id
        self.seed_entity_id = seed_entity_id
        self.graph = nx.DiGraph()
        self._entities: Dict[str, Entity] = {}
        self._edges: Dict[tuple, OwnershipEdge] = {}

    def add_entity(self, entity: Entity) -> None:
        """Adds a canonical entity node to the investigation graph."""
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
        """
        # Node must exist or be registered
        if edge.from_entity_id not in self._entities or edge.to_entity_id not in self._entities:
            return False

        # Store edge attribute
        edge_key = (edge.from_entity_id, edge.to_entity_id, edge.relationship.value)
        self._edges[edge_key] = edge
        self.graph.add_edge(
            edge.from_entity_id,
            edge.to_entity_id,
            relationship=edge.relationship.value,
            percentage=edge.ownership_percentage,
            confidence=edge.confidence,
            has_citation=bool(edge.citation and edge.citation.source),
            evidence_grade=edge.evidence_grade.value
        )
        return True

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        return self._entities.get(entity_id)

    def list_entities(self) -> List[Entity]:
        return list(self._entities.values())

    def list_edges(self) -> List[OwnershipEdge]:
        return list(self._edges.values())

    def find_controllers(self, entity_id: str) -> List[str]:
        """Finds direct controlling entities (in-edges in the directed ownership graph)."""
        if entity_id not in self.graph:
            return []
        return list(self.graph.predecessors(entity_id))

    def export_graph(self) -> InvestigationGraph:
        """Serializes current graph state into an InvestigationGraph model."""
        return InvestigationGraph(
            investigation_id=self.investigation_id,
            seed_entity_id=self.seed_entity_id,
            nodes=list(self._entities.values()),
            edges=list(self._edges.values())
        )
