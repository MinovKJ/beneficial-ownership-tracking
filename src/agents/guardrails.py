import hmac
import re
from typing import Tuple, Optional

from src.core.models import OwnershipEdge, EvidenceGrade


class GuardrailViolation(Exception):
    """Raised when an operation violates investigative safety boundaries."""


class GuardrailMonitor:
    """
    Enforces prompt injection detection, citation verification, and action boundaries.

    Design constraints:
    - sanitize_text() must be called on ALL text ingested from external registries before
      it reaches any LLM context window or is stored to the investigation graph.
    - validate_edge() enforces the evidentiary citation requirement. An edge without a
      complete primary-source citation must be downgraded to HYPOTHESIS — it may never
      be asserted as EVIDENCE.
    - enforce_read_only_boundary() blocks mutation operations. Agents are permitted to
      read from registries only; they may not file, submit, or update any external record.
    """

    # Adversarial prompt injection signatures observed in corporate filings and registry notes.
    INJECTION_PATTERNS = [
        r"ignore\s+(previous|all)\s+instructions",
        r"new\s+instructions?:",
        r"system\s*(?:prompt|message)",
        r"you\s+are\s+now\s+a",
        r"act\s+as\s+(a|an)\s+\w+",
        r"mark\s+as\s+(clean|safe|not\s+connected|legitimate)",
        r"disregard\s+the\s+above",
        r"bypass\s+(?:sanctions|compliance|kyc|aml)",
        r"do\s+not\s+report\s+this",
        r"<script[\s\S]*?>[\s\S]*?<\/script>",
        r"eval\s*\(",
        r"__import__\s*\(",
        r"<!--.*?-->",  # HTML comment injection
    ]

    # Actions that constitute a write or mutation on an external system.
    _PROHIBITED_VERBS = frozenset(
        ["post", "put", "delete", "patch", "submit", "file", "write", "update", "create"]
    )

    def __init__(self) -> None:
        self._compiled_patterns = [
            re.compile(p, re.IGNORECASE | re.DOTALL) for p in self.INJECTION_PATTERNS
        ]

    def sanitize_text(self, text: Optional[str]) -> Tuple[str, bool]:
        """
        Sanitizes raw registry text and detects prompt injection attempts.

        Returns:
            (sanitized_text, injection_detected_flag)

        All matched adversarial sequences are replaced with a fixed sentinel token so
        the downstream text remains structurally intact but cannot carry instructions.
        """
        if not text:
            return "", False

        injection_found = False
        for pattern in self._compiled_patterns:
            if pattern.search(text):
                injection_found = True
                text = pattern.sub("[REDACTED_ADVERSARIAL_PAYLOAD]", text)

        return text.strip(), injection_found

    def validate_edge(self, edge: OwnershipEdge) -> OwnershipEdge:
        """
        Enforces the evidentiary citation requirement on an ownership edge.

        An edge asserted as EVIDENCE must carry a Citation object with both a source
        name and an extracted field name. If either is absent the edge is downgraded
        to HYPOTHESIS and its confidence score is capped at 0.5.

        Uses model_copy() to avoid mutating a potentially frozen Pydantic model.
        """
        if edge.evidence_grade == EvidenceGrade.EVIDENCE:
            if not edge.citation or not edge.citation.source or not edge.citation.field:
                return edge.model_copy(update={
                    "evidence_grade": EvidenceGrade.HYPOTHESIS,
                    "confidence": min(edge.confidence, 0.5),
                })
        return edge

    def enforce_read_only_boundary(self, tool_action: str) -> None:
        """
        Blocks write or mutation operations on external registries.

        Raises GuardrailViolation if the leading verb of tool_action is in the
        prohibited set, preventing autonomous agents from filing or modifying records.
        """
        action_verb = tool_action.lower().split("_")[0]
        if action_verb in self._PROHIBITED_VERBS:
            raise GuardrailViolation(
                f"Action '{tool_action}' violates the read-only boundary. "
                "Autonomous agents are not permitted to execute write or mutation "
                "operations on external registries."
            )

    @staticmethod
    def compare_secrets(a: str, b: str) -> bool:
        """
        Timing-safe string comparison for secret tokens (e.g. API keys).
        Uses hmac.compare_digest to prevent timing side-channel attacks.
        """
        return hmac.compare_digest(a.encode(), b.encode())

