import logging
from pydantic import BaseModel, Field
from tenacity import retry, stop_after_attempt, wait_exponential

from src.core.models import VerificationResponse, EvidenceGrade, ComplianceRecommendation
from src.config import settings

logger = logging.getLogger(__name__)

# Maximum characters allowed in Gemini prompt before falling back to rule-based summary
MAX_PROMPT_CHAR_LIMIT = 30_000


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
def _call_gemini_api_with_retry(client, model: str, contents: str, config):
    """Executes Gemini content generation with exponential-backoff retry."""
    return client.models.generate_content(
        model=model,
        contents=contents,
        config=config,
    )


class ComplianceSummary(BaseModel):
    executive_summary: str = Field(..., description="High-level narrative summary of investigation findings")
    ownership_structure_analysis: str = Field(..., description="Breakdown of multi-hop ownership layers identified")
    key_risk_drivers: list[str] = Field(default_factory=list, description="Primary AML or sanctions risk factors detected")
    recommendation: ComplianceRecommendation = Field(
        ...,
        description="Structured KYB disposition. APPROVE | STANDARD_REVIEW | ENHANCED_DUE_DILIGENCE | REJECT"
    )
    evidence_quality: str = Field(..., description="Assessment of primary source citation grounding across the evidence chain")


class ReportGeneratorAgent:
    """
    Synthesizes investigation graphs into audit-ready KYB compliance reports.

    Uses Gemini structured JSON output when API credentials are present.
    Falls back to a deterministic rule-based synthesis path when offline.

    The recommendation field is always a ComplianceRecommendation enum value,
    never a free-form string, to enforce downstream type safety.
    """

    def __init__(self) -> None:
        self._gemini_client = None
        self._init_gemini()

    def _init_gemini(self) -> None:
        if not settings.google_api_key:
            return
        try:
            from google import genai  # type: ignore
            self._gemini_client = genai.Client(api_key=settings.google_api_key)
            logger.info("ReportGeneratorAgent: Gemini client initialised.")
        except Exception as exc:
            logger.debug("ReportGeneratorAgent: Gemini unavailable (%s). Using rule-based path.", exc)

    def generate_report(self, response: VerificationResponse) -> ComplianceSummary:
        """Generates a structured compliance summary from a completed investigation."""
        if self._gemini_client:
            try:
                raw_summary = self._generate_with_gemini(response)
                return self._enforce_recommendation_consistency(raw_summary, response)
            except Exception as exc:
                logger.warning("Gemini report generation failed (%s). Falling back to rule-based path.", exc)

        return self._generate_rule_based(response)

    def _generate_with_gemini(self, response: VerificationResponse) -> ComplianceSummary:
        from google.genai import types  # type: ignore

        # High 15: Summarise/trim nodes and edges rather than passing full raw graph dumps
        sample_nodes = [
            f"- {n.name} ({n.entity_type.value}, {n.jurisdiction or 'N/A'})"
            for n in response.ownership_graph.nodes[:30]
        ]
        # Build name lookup so the LLM receives human-readable entity names, not internal IDs
        entity_name_lookup = {n.id: n.name for n in response.ownership_graph.nodes}
        sample_edges = [
            f"- {entity_name_lookup.get(e.from_entity_id, e.from_entity_id)} -> "
            f"{entity_name_lookup.get(e.to_entity_id, e.to_entity_id)} "
            f"[{e.relationship.value}, {e.ownership_percentage or 0}%]"
            for e in response.ownership_graph.edges[:30]
        ]
        nodes_summary = "\n        ".join(sample_nodes) or "None"
        edges_summary = "\n        ".join(sample_edges) or "None"

        prompt = f"""
        You are a Senior Anti-Money Laundering (AML) Compliance Officer conducting a KYB review.
        Analyse the following beneficial ownership investigation and produce a structured compliance report.

        Seed Entity    : {response.seed_entity.name} (Jurisdiction: {response.seed_entity.jurisdiction})
        Risk Score     : {response.risk_score} (scale 0.0–1.0)
        Risk Flags     : {[f.value for f in response.risk_flags]}
        Identified UBOs: {[u.name for u in response.ultimate_beneficial_owners]}
        Evidence Grade : {response.evidence_grade.value}
        Graph Summary  : {len(response.ownership_graph.nodes)} nodes, {len(response.ownership_graph.edges)} edges
        Sample Nodes   :
        {nodes_summary}
        Sample Edges   :
        {edges_summary}

        Base your recommendation strictly on the risk score:
        - Score >= 0.6  → ENHANCED_DUE_DILIGENCE
        - Score >= 0.3  → STANDARD_REVIEW
        - Score < 0.3   → APPROVE
        - REJECT only if a sanctions match is confirmed.

        Do not introduce facts not present in the graph data above.
        """

        # Med 29: Token / character estimate guard before calling generate_content
        if len(prompt) > MAX_PROMPT_CHAR_LIMIT:
            logger.warning(
                "Prompt character length (%d) exceeds limit (%d). Falling back to rule-based generation.",
                len(prompt),
                MAX_PROMPT_CHAR_LIMIT,
            )
            return self._generate_rule_based(response)

        # Critical 5: call with exponential retry
        model_name = getattr(settings, "gemini_model", "gemini-3.8-flash")
        result = _call_gemini_api_with_retry(
            self._gemini_client,
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ComplianceSummary,
                temperature=0.1,  # Low temperature: compliance reports must be deterministic
            ),
        )
        raw_text = getattr(result, "text", "") or ""
        cleaned_text = raw_text.strip()
        if cleaned_text.startswith("```"):
            lines = cleaned_text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            cleaned_text = "\n".join(lines).strip()

        if not cleaned_text:
            logger.warning("Gemini returned empty payload. Falling back to rule-based generation.")
            return self._generate_rule_based(response)

        return ComplianceSummary.model_validate_json(cleaned_text)

    def _enforce_recommendation_consistency(
        self, summary: ComplianceSummary, response: VerificationResponse
    ) -> ComplianceSummary:
        """
        Post-generation guardrail: ensures the Gemini-generated recommendation is
        consistent with the documented risk score thresholds and sanctions rule.
        Overrides hallucinated recommendations to match deterministic rule-based logic.
        """
        has_sanctions = any(f.value == "sanctions_match" for f in response.risk_flags)
        if has_sanctions:
            correct_rec = ComplianceRecommendation.REJECT
        elif response.risk_score >= 0.6:
            correct_rec = ComplianceRecommendation.ENHANCED_DUE_DILIGENCE
        elif response.risk_score >= 0.3:
            correct_rec = ComplianceRecommendation.STANDARD_REVIEW
        else:
            correct_rec = ComplianceRecommendation.APPROVE

        if summary.recommendation != correct_rec:
            logger.warning(
                "Gemini recommendation '%s' overridden to '%s' per risk score %.2f (sanctions=%s).",
                summary.recommendation.value,
                correct_rec.value,
                response.risk_score,
                has_sanctions,
            )
            return summary.model_copy(update={"recommendation": correct_rec})
        return summary

    def _generate_rule_based(self, response: VerificationResponse) -> ComplianceSummary:
        """Deterministic compliance report used when Gemini is unavailable or fails."""
        # Risk label mapping: 0.00-0.39 Low, 0.40-0.69 Elevated, 0.70-0.89 High, 0.90-1.00 Critical
        if response.risk_score >= 0.90:
            risk_level = "CRITICAL"
        elif response.risk_score >= 0.70:
            risk_level = "HIGH"
        elif response.risk_score >= 0.40:
            risk_level = "ELEVATED"
        else:
            risk_level = "LOW"

        # Derive structured recommendation from risk score
        if any(f.value == "sanctions_match" for f in response.risk_flags):
            recommendation = ComplianceRecommendation.REJECT
        elif response.risk_score >= 0.6:
            recommendation = ComplianceRecommendation.ENHANCED_DUE_DILIGENCE
        elif response.risk_score >= 0.3:
            recommendation = ComplianceRecommendation.STANDARD_REVIEW
        else:
            recommendation = ComplianceRecommendation.APPROVE

        total_ubos = len(response.ultimate_beneficial_owners)
        if total_ubos == 0:
            formatted_ubos = "None directly confirmed"
        elif total_ubos <= 5:
            formatted_ubos = ", ".join(u.name for u in response.ultimate_beneficial_owners)
        else:
            first_five = ", ".join(u.name for u in response.ultimate_beneficial_owners[:5])
            formatted_ubos = f"{first_five} (and {total_ubos - 5} more)"

        exec_summary = (
            f"Investigation for '{response.seed_entity.name}' completed with a risk rating of {risk_level} "
            f"(Score: {response.risk_score:.2f}). "
            f"Traversed {len(response.ownership_graph.nodes)} entities across "
            f"{len(response.ownership_graph.edges)} validated relationship links."
        )

        structure_analysis = (
            f"Identified {total_ubos} Ultimate Beneficial Owner(s): "
            f"{formatted_ubos}. "
            f"Graph topology reveals {len(response.risk_flags)} structural anomaly flag(s)."
        )

        drivers = (
            [f.value.replace("_", " ").title() for f in response.risk_flags]
            or ["No elevated risk factors detected"]
        )

        evidence_quality = (
            "FULLY_GROUNDED: All asserted relationships cite primary corporate registry filings."
            if response.evidence_grade == EvidenceGrade.EVIDENCE
            else "HYPOTHESIS_PRESENT: One or more relationship links lack a complete primary source citation."
        )

        return ComplianceSummary(
            executive_summary=exec_summary,
            ownership_structure_analysis=structure_analysis,
            key_risk_drivers=drivers,
            recommendation=recommendation,
            evidence_quality=evidence_quality,
        )


