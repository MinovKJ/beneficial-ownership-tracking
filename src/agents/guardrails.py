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
        r"(?s)<!--.*?-->",  # HTML comment injection with multi-line matching
    ]

    # Pre-compiled regex patterns at class level to avoid repeated compilation across requests
    _COMPILED_PATTERNS = [
        re.compile(p, re.IGNORECASE | re.DOTALL) for p in INJECTION_PATTERNS
    ]

    # Actions that constitute a write or mutation on an external system.
    _PROHIBITED_VERBS = frozenset(
        ["post", "put", "delete", "patch", "submit", "file", "write", "update", "create"]
    )

    # Configurable confidence cap for uncited relationships
    DEFAULT_UNCONFIRMED_CONFIDENCE_CAP: float = 0.5

    def __init__(self, unconfirmed_confidence_cap: float = DEFAULT_UNCONFIRMED_CONFIDENCE_CAP) -> None:
        self.unconfirmed_confidence_cap = unconfirmed_confidence_cap
        self._compiled_patterns = self._COMPILED_PATTERNS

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
        to HYPOTHESIS and its confidence score is capped at unconfirmed_confidence_cap.

        Uses model_copy() to avoid mutating a potentially frozen Pydantic model.
        """
        if edge.evidence_grade == EvidenceGrade.EVIDENCE:
            if not edge.citation or not edge.citation.source or not edge.citation.field:
                return edge.model_copy(update={
                    "evidence_grade": EvidenceGrade.HYPOTHESIS,
                    "confidence": min(edge.confidence, self.unconfirmed_confidence_cap),
                })
        return edge

    def enforce_read_only_boundary(self, tool_action: str) -> None:
        """
        Blocks write or mutation operations on external registries.

        Normalises tool_action casing and splits on underscore to extract the leading verb.
        Raises GuardrailViolation if the verb is in the prohibited set.
        """
        # Normalise casing and separate tokens (e.g., 'CREATE_RECORD' -> 'create')
        action_verb = tool_action.strip().lower().split("_")[0]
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

