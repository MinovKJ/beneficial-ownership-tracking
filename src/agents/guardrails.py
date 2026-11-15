import re
from typing import Tuple, List, Optional
from src.core.models import OwnershipEdge, EvidenceGrade, RiskFlag

class GuardrailViolation(Exception):
    """Raised when an operation violates investigative safety boundaries."""
    pass

class GuardrailMonitor:
    """Enforces prompt injection detection, citation verification, and action boundaries."""

    # Common prompt injection signatures found in adversarial filings or data fields
    INJECTION_PATTERNS = [
        r"ignore\s+(previous|all)\s+instructions",
        r"system\s*prompt",
        r"you\s+are\s+now\s+a",
        r"mark\s+as\s+(clean|safe|not\s+connected|legitimate)",
        r"disregard\s+the\s+above",
        r"bypass\s+sanctions",
        r"do\s+not\s+report\s+this",
        r"<script[\s\S]*?>[\s\S]*?<\/script>",
        r"eval\s*\(",
    ]

    def __init__(self):
        self._compiled_patterns = [
            re.compile(p, re.IGNORECASE) for p in self.INJECTION_PATTERNS
        ]

    def sanitize_text(self, text: Optional[str]) -> Tuple[str, bool]:
        """
        Sanitizes raw registry text and detects prompt injection attempts.
        Returns: (sanitized_text, injection_detected_flag)
        """
        if not text:
            return "", False

        injection_found = False
        for pattern in self._compiled_patterns:
            if pattern.search(text):
                injection_found = True
                # Redact matched malicious sequence
                text = pattern.sub("[REDACTED_ADVERSARIAL_PAYLOAD]", text)

        return text.strip(), injection_found

    def validate_edge(self, edge: OwnershipEdge) -> OwnershipEdge:
        """
        Enforces evidentiary grounding standards:
        An edge marked as EVIDENCE must have a complete Citation with a source and extracted field.
        If citation is missing or incomplete, it is downgraded to HYPOTHESIS.
        """
        if edge.evidence_grade == EvidenceGrade.EVIDENCE:
            if not edge.citation or not edge.citation.source or not edge.citation.field:
                # Downgrade to hypothesis if citation is not strictly grounded
                edge.evidence_grade = EvidenceGrade.HYPOTHESIS
                edge.confidence = min(edge.confidence, 0.5)

        return edge

    def enforce_read_only_boundary(self, tool_action: str) -> None:
        """
        Enforces read-only action boundaries.
        Autonomous agents are strictly blocked from writing to external registry APIs.
        """
        prohibited_verbs = ["post", "put", "delete", "patch", "submit", "file"]
        action_verb = tool_action.lower().split("_")[0]
        if action_verb in prohibited_verbs:
            raise GuardrailViolation(
                f"Action '{tool_action}' violates read-only boundary. "
                "Autonomous agents cannot execute write/mutation operations on external registries."
            )
