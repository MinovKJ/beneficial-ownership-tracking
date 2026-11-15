import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field

from src.core.models import VerificationResponse, EvidenceGrade
from src.config import settings

logger = logging.getLogger(__name__)


class ComplianceSummary(BaseModel):
    executive_summary: str = Field(..., description="High-level summary of findings")
    ownership_structure_analysis: str = Field(..., description="Breakdown of multi-hop ownership layers")
    key_risk_drivers: list[str] = Field(default_factory=list, description="Primary AML/sanctions risk factors detected")
    recommendation: str = Field(..., description="KYB recommendation: APPROVE, ENHANCED_DUE_DILIGENCE, or REJECT")
    evidence_quality: str = Field(..., description="Assessment of primary source citation grounding")


class ReportGeneratorAgent:
    """
    Synthesizes complex investigation graphs into audit-ready KYB compliance reports.
    Leverages Gemini with structured JSON schema output when API keys are available,
    falling back gracefully to deterministic rule-based synthesis.
    """

    def __init__(self):
        self._gemini_client = None
        self._init_gemini()

    def _init_gemini(self) -> None:
        if not settings.google_api_key:
            return
        try:
            from google import genai
            self._gemini_client = genai.Client(api_key=settings.google_api_key)
            logger.info("ReportGeneratorAgent: Gemini client successfully initialized.")
        except Exception as e:
            logger.debug("ReportGeneratorAgent: Gemini client unavailable (%s). Using rule-based generator.", e)

    def generate_report(self, response: VerificationResponse) -> ComplianceSummary:
        """Generates a structured compliance summary from an active investigation."""
        if self._gemini_client:
            try:
                return self._generate_with_gemini(response)
            except Exception as e:
                logger.warning("Gemini report generation failed (%s). Falling back to rule-based.", e)

        return self._generate_rule_based(response)

    def _generate_with_gemini(self, response: VerificationResponse) -> ComplianceSummary:
        from google.genai import types

        prompt = f"""
        You are a Senior Anti-Money Laundering (AML) Compliance Officer.
        Analyze this beneficial ownership investigation graph and generate a structured KYB compliance report.

        Seed Entity: {response.seed_entity.name} (Jurisdiction: {response.seed_entity.jurisdiction})
        Composite Risk Score: {response.risk_score} (Scale 0.0 - 1.0)
        Detected Risk Flags: {[f.value for f in response.risk_flags]}
        Identified UBOs: {[u.name for u in response.ultimate_beneficial_owners]}
        Evidence Grade: {response.evidence_grade.value}
        Total Nodes: {len(response.ownership_graph.nodes)}
        Total Edges: {len(response.ownership_graph.edges)}

        Enforce strict objectivity and ground all claims in the provided graph evidence.
        """

        result = self._gemini_client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ComplianceSummary,
                temperature=0.2,
            )
        )
        return ComplianceSummary.model_validate_json(result.text)

    def _generate_rule_based(self, response: VerificationResponse) -> ComplianceSummary:
        """Deterministic compliance report generation when offline or no API key is provided."""
        risk_level = "HIGH" if response.risk_score >= 0.6 else "MEDIUM" if response.risk_score >= 0.3 else "LOW"

        if response.risk_score >= 0.6:
            recommendation = "ENHANCED_DUE_DILIGENCE: Escalate to Senior Compliance Analyst before account activation."
        elif response.risk_score >= 0.3:
            recommendation = "STANDARD_REVIEW: Request verified identity documentation for declared controllers."
        else:
            recommendation = "APPROVE: Straight-through processing approved under automated KYB policy."

        ubo_names = [u.name for u in response.ultimate_beneficial_owners] or ["None directly confirmed"]

        exec_summary = (
            f"Investigation for '{response.seed_entity.name}' completed with a risk rating of {risk_level} "
            f"(Score: {response.risk_score}). Traversed {len(response.ownership_graph.nodes)} entities across "
            f"{len(response.ownership_graph.edges)} validated relationship links."
        )

        structure_analysis = (
            f"Identified {len(response.ultimate_beneficial_owners)} Ultimate Beneficial Owner(s): {', '.join(ubo_names)}. "
            f"Graph topology reveals {len(response.risk_flags)} structural anomaly flag(s)."
        )

        drivers = [f.value.replace("_", " ").title() for f in response.risk_flags] or ["No elevated risk factors detected"]

        evidence_quality = (
            "FULLY_GROUNDED: All asserted relationships match primary corporate registry filings."
            if response.evidence_grade == EvidenceGrade.EVIDENCE
            else "HYPOTHESIS_PRESENT: One or more relationship links lack complete primary source filings."
        )

        return ComplianceSummary(
            executive_summary=exec_summary,
            ownership_structure_analysis=structure_analysis,
            key_risk_drivers=drivers,
            recommendation=recommendation,
            evidence_quality=evidence_quality
        )

