import pytest
from src.agents.risk_scorer import RiskScoringAgent
from src.core.models import (
    Entity,
    EntityType,
    OwnershipEdge,
    RelationshipType,
    InvestigationGraph,
    RiskFlag,
    EvidenceGrade
)

def test_circular_ownership_detection():
    scorer = RiskScoringAgent()
    
    # Construct a 2-hop circular ownership graph: A -> B -> A
    node_a = Entity(id="comp_a", name="Company Alpha Ltd", entity_type=EntityType.COMPANY, jurisdiction="GB")
    node_b = Entity(id="comp_b", name="Company Beta S.A.", entity_type=EntityType.COMPANY, jurisdiction="PA")

    edge_1 = OwnershipEdge(
        from_entity_id="comp_a",
        to_entity_id="comp_b",
        relationship=RelationshipType.SHAREHOLDER,
        evidence_grade=EvidenceGrade.EVIDENCE
    )
    edge_2 = OwnershipEdge(
        from_entity_id="comp_b",
        to_entity_id="comp_a",
        relationship=RelationshipType.SHAREHOLDER,
        evidence_grade=EvidenceGrade.EVIDENCE
    )

    graph = InvestigationGraph(
        investigation_id="inv_test_cycle",
        seed_entity_id="comp_a",
        nodes=[node_a, node_b],
        edges=[edge_1, edge_2]
    )

    risk_score, flags = scorer.evaluate_graph(graph)

    assert RiskFlag.CIRCULAR_OWNERSHIP in flags
    assert RiskFlag.HIGH_RISK_JURISDICTION in flags  # Panama (PA) is in secrecy list
    assert risk_score >= 0.50

def test_nominee_factory_detection():
    scorer = RiskScoringAgent()
    
    nominee = Entity(
        id="nominee_co",
        name="Offshore Nominee Services Corp",
        entity_type=EntityType.COMPANY,
        metadata={"corporate_director_count": 650}
    )

    graph = InvestigationGraph(
        investigation_id="inv_test_nominee",
        seed_entity_id="nominee_co",
        nodes=[nominee],
        edges=[]
    )

    risk_score, flags = scorer.evaluate_graph(graph)
    assert RiskFlag.NOMINEE_FACTORY in flags
    assert risk_score >= 0.30
