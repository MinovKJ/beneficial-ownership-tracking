import pytest
from src.agents.report_generator import ReportGeneratorAgent, ComplianceSummary
from src.core.models import (
    Entity,
    EntityType,
    InvestigationGraph,
    VerificationResponse,
    EvidenceGrade,
    RiskFlag
)


def test_rule_based_report_generation():
    agent = ReportGeneratorAgent()

    seed = Entity(id="comp_target", name="Target Offshore Holdings Ltd", entity_type=EntityType.COMPANY, jurisdiction="VG")
    ubo = Entity(id="person_owner", name="Jane Doe", entity_type=EntityType.INDIVIDUAL, jurisdiction="GB")
    graph = InvestigationGraph(
        investigation_id="inv_report_test",
        seed_entity_id="comp_target",
        nodes=[seed, ubo],
        edges=[]
    )
    response = VerificationResponse(
        investigation_id="inv_report_test",
        seed_entity=seed,
        ownership_graph=graph,
        risk_score=0.75,
        risk_flags=[RiskFlag.CIRCULAR_OWNERSHIP, RiskFlag.HIGH_RISK_JURISDICTION],
        ultimate_beneficial_owners=[ubo],
        evidence_grade=EvidenceGrade.EVIDENCE,
        audit_log_id="audit_report_test"
    )

    report = agent.generate_report(response)

    assert isinstance(report, ComplianceSummary)
    assert "Target Offshore Holdings Ltd" in report.executive_summary
    assert "Jane Doe" in report.ownership_structure_analysis
    assert "ENHANCED_DUE_DILIGENCE" in report.recommendation
    assert any("Circular Ownership" in d for d in report.key_risk_drivers)
    assert "FULLY_GROUNDED" in report.evidence_quality

