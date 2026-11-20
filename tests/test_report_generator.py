import pytest
from unittest.mock import MagicMock, patch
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


# ---------------------------------------------------------------------------
# NEW: Gemini model configuration correctness tests
# ---------------------------------------------------------------------------

def test_gemini_model_config_is_correct():
    """
    Verifies that the configured Gemini model ID is the correct production value.
    'gemini-3.8-flash' (old incorrect string) must NOT appear anywhere.
    """
    from src.config import settings
    assert settings.gemini_model == "gemini-2.5-flash-preview-05-20", (
        f"Incorrect model ID in settings: '{settings.gemini_model}'. "
        "Expected 'gemini-2.5-flash-preview-05-20'."
    )
    assert "3.8" not in settings.gemini_model, (
        "Model ID still references the invalid 'gemini-3.8-flash' string."
    )


def test_report_generator_fallback_model_id_is_correct():
    """
    Verifies that the fallback model string hardcoded in report_generator.py
    is the correct production value, not the old incorrect 'gemini-3.8-flash'.
    """
    import inspect
    from src.agents import report_generator as rg_module
    source = inspect.getsource(rg_module)
    assert "gemini-3.8-flash" not in source, (
        "Stale fallback model ID 'gemini-3.8-flash' found in report_generator.py source. "
        "Replace with 'gemini-2.5-flash-preview-05-20'."
    )


def test_report_generator_gemini_path_calls_correct_model():
    """
    Verifies that the _generate_with_gemini() path passes the correct model ID
    ('gemini-2.5-flash-preview-05-20') to the Gemini client's generate_content call.
    Uses a mock to intercept the actual API call without making a network request.
    """
    from src.config import settings

    agent = ReportGeneratorAgent()

    # Build a minimal investigation response
    seed = Entity(id="comp_x", name="Test Corp", entity_type=EntityType.COMPANY, jurisdiction="VG")
    graph = InvestigationGraph(
        investigation_id="inv_gemini_model_test",
        seed_entity_id="comp_x",
        nodes=[seed],
        edges=[],
    )
    response = VerificationResponse(
        investigation_id="inv_gemini_model_test",
        seed_entity=seed,
        ownership_graph=graph,
        risk_score=0.4,
        risk_flags=[],
        ultimate_beneficial_owners=[],
        evidence_grade=EvidenceGrade.EVIDENCE,
        audit_log_id="audit_gemini_model_test",
    )

    captured_model = []

    def fake_generate_content(model, contents, config):
        captured_model.append(model)
        # Return a mock result that looks like a valid ComplianceSummary JSON
        mock_result = MagicMock()
        mock_result.text = (
            '{"executive_summary": "Test summary.", '
            '"ownership_structure_analysis": "Single node.", '
            '"key_risk_drivers": [], '
            '"recommendation": "STANDARD_REVIEW", '
            '"evidence_quality": "FULLY_GROUNDED"}'
        )
        return mock_result

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = fake_generate_content
    agent._gemini_client = mock_client

    # Patch the retry wrapper to call our fake directly (bypass tenacity for speed)
    with patch("src.agents.report_generator._call_gemini_api_with_retry",
               side_effect=lambda client, model, contents, config: fake_generate_content(model, contents, config)):
        try:
            agent._generate_with_gemini(response)
        except Exception:
            pass  # We only care about the model name captured

    assert len(captured_model) >= 1, "generate_content was never called"
    assert captured_model[0] == settings.gemini_model, (
        f"Wrong model passed to Gemini API: '{captured_model[0]}'. "
        f"Expected: '{settings.gemini_model}'"
    )
    assert captured_model[0] == "gemini-2.5-flash-preview-05-20", (
        f"Model ID mismatch: got '{captured_model[0]}'"
    )


def test_enforce_recommendation_consistency_overrides_hallucination():
    """
    Verifies the guardrail: if Gemini returns APPROVE on a sanctions-matched entity,
    _enforce_recommendation_consistency must override it to REJECT.
    """
    agent = ReportGeneratorAgent()

    seed = Entity(id="comp_s", name="Sanctioned Corp", entity_type=EntityType.COMPANY, jurisdiction="IR")
    graph = InvestigationGraph(
        investigation_id="inv_guardrail_test",
        seed_entity_id="comp_s",
        nodes=[seed],
        edges=[],
    )
    response = VerificationResponse(
        investigation_id="inv_guardrail_test",
        seed_entity=seed,
        ownership_graph=graph,
        risk_score=0.95,
        risk_flags=[RiskFlag.SANCTIONS_MATCH],
        ultimate_beneficial_owners=[],
        evidence_grade=EvidenceGrade.EVIDENCE,
        audit_log_id="audit_guardrail_test",
    )

    # Simulate Gemini hallucinating APPROVE despite a sanctions match
    hallucinated_summary = ComplianceSummary(
        executive_summary="Entity appears clean.",
        ownership_structure_analysis="Single-layer structure.",
        key_risk_drivers=[],
        recommendation=ComplianceRecommendation.APPROVE,  # WRONG — should be REJECT
        evidence_quality="FULLY_GROUNDED",
    )

    corrected = agent._enforce_recommendation_consistency(hallucinated_summary, response)
    assert corrected.recommendation == ComplianceRecommendation.REJECT, (
        "Guardrail must override APPROVE → REJECT when sanctions_match flag is present"
    )
