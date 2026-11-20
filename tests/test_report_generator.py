import pytest
from src.agents.report_generator import ReportGeneratorAgent, ComplianceSummary
from src.core.models import (
    ComplianceRecommendation,
    Entity,
    EntityType,
    InvestigationGraph,
    VerificationResponse,
    EvidenceGrade,
    RiskFlag,
)


def test_rule_based_report_high_risk():
    """High-risk investigation (score >= 0.6) must produce ENHANCED_DUE_DILIGENCE recommendation."""
    agent = ReportGeneratorAgent()

    seed = Entity(id="comp_target", name="Target Offshore Holdings Ltd", entity_type=EntityType.COMPANY, jurisdiction="VG")
    ubo = Entity(id="person_owner", name="Jane Doe", entity_type=EntityType.INDIVIDUAL, jurisdiction="GB")
    graph = InvestigationGraph(
        investigation_id="inv_report_test",
        seed_entity_id="comp_target",
        nodes=[seed, ubo],
        edges=[],
    )
    response = VerificationResponse(
        investigation_id="inv_report_test",
        seed_entity=seed,
        ownership_graph=graph,
        risk_score=0.75,
        risk_flags=[RiskFlag.CIRCULAR_OWNERSHIP, RiskFlag.HIGH_RISK_JURISDICTION],
        ultimate_beneficial_owners=[ubo],
        evidence_grade=EvidenceGrade.EVIDENCE,
        audit_log_id="audit_report_test",
    )

    report = agent._generate_rule_based(response)

    assert isinstance(report, ComplianceSummary)
    assert "Target Offshore Holdings Ltd" in report.executive_summary
    assert "Jane Doe" in report.ownership_structure_analysis
    # Recommendation is now a typed enum — not a free-form string
    assert report.recommendation == ComplianceRecommendation.ENHANCED_DUE_DILIGENCE
    assert any("Circular Ownership" in d for d in report.key_risk_drivers)
    assert "FULLY_GROUNDED" in report.evidence_quality


def test_rule_based_report_low_risk():
    """Low-risk investigation (score < 0.3) must produce APPROVE recommendation."""
    agent = ReportGeneratorAgent()

    seed = Entity(id="comp_clean", name="Smallco Ltd", entity_type=EntityType.COMPANY, jurisdiction="GB")
    graph = InvestigationGraph(
        investigation_id="inv_low_risk",
        seed_entity_id="comp_clean",
        nodes=[seed],
        edges=[],
    )
    response = VerificationResponse(
        investigation_id="inv_low_risk",
        seed_entity=seed,
        ownership_graph=graph,
        risk_score=0.10,
        risk_flags=[],
        ultimate_beneficial_owners=[],
        evidence_grade=EvidenceGrade.EVIDENCE,
        audit_log_id="audit_low_risk",
    )

    report = agent._generate_rule_based(response)
    assert report.recommendation == ComplianceRecommendation.APPROVE


def test_rule_based_report_sanctions_match_rejects():
    """A sanctions match must produce a REJECT disposition regardless of numeric risk score."""
    agent = ReportGeneratorAgent()

    seed = Entity(id="comp_sanctioned", name="Blacklisted Holdings", entity_type=EntityType.COMPANY, jurisdiction="IR")
    graph = InvestigationGraph(
        investigation_id="inv_sanctions",
        seed_entity_id="comp_sanctioned",
        nodes=[seed],
        edges=[],
    )
    response = VerificationResponse(
        investigation_id="inv_sanctions",
        seed_entity=seed,
        ownership_graph=graph,
        risk_score=0.95,
        risk_flags=[RiskFlag.SANCTIONS_MATCH],
        ultimate_beneficial_owners=[],
        evidence_grade=EvidenceGrade.EVIDENCE,
        audit_log_id="audit_sanctions",
    )

    report = agent._generate_rule_based(response)
    assert report.recommendation == ComplianceRecommendation.REJECT

