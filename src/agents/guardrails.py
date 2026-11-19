import hmac
import re
import unicodedata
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

        # Decompose unicode characters (e.g. mathematical bold/sans-serif homoglyphs) to ASCII
        # equivalents to prevent adversarial homoglyph bypass.
        normalized_for_scan = unicodedata.normalize("NFKD", text)

        injection_found = False
        for pattern in self._compiled_patterns:
            if pattern.search(text):
                injection_found = True
                text = pattern.sub("[REDACTED_ADVERSARIAL_PAYLOAD]", text)
            elif pattern.search(normalized_for_scan):
                injection_found = True
                text = "[REDACTED_ADVERSARIAL_PAYLOAD]"

        return text.strip(), injection_found

    def validate_edge(self, edge: OwnershipEdge) -> OwnershipEdge:
        """
        Enforces the evidentiary citation requirement on an ownership edge.

        An edge asserted as EVIDENCE must carry a Citation object with both a source
        name and an extracted field name. If either is absent the edge is downgraded
        to HYPOTHESIS and its confidence score is capped at unconfirmed_confidence_cap.
        Any edge lacking a complete primary source citation is capped at unconfirmed_confidence_cap.

        Uses model_copy() to avoid mutating a potentially frozen Pydantic model.
        """
        has_valid_citation = bool(edge.citation and edge.citation.source and edge.citation.field)
        if not has_valid_citation:
            new_grade = EvidenceGrade.HYPOTHESIS if edge.evidence_grade == EvidenceGrade.EVIDENCE else edge.evidence_grade
            new_conf = min(edge.confidence, self.unconfirmed_confidence_cap)
            return edge.model_copy(update={
                "evidence_grade": new_grade,
                "confidence": new_conf,
            })
        return edge

    def enforce_read_only_boundary(self, tool_action: str) -> None:
        """
        Blocks write or mutation operations on external registries.

        Matches prohibited verbs on word boundaries (delimiters, end of string, or camelCase transitions)
        to prevent false positives on words like 'postcode' or 'file_search'.
        """
        clean = tool_action.strip()
        pattern = r"^(?:" + "|".join(self._PROHIBITED_VERBS) + r")(?=[A-Z_\-\d]|$)"
        if re.search(pattern, clean):
            raise GuardrailViolation(
                f"Action '{tool_action}' violates the read-only boundary. "
                "Autonomous agents are not permitted to execute write or mutation "
                "operations on external registries."
            )

    @staticmethod
    def compare_secrets(a: Optional[str], b: Optional[str]) -> bool:
        """
        Timing-safe string comparison for secret tokens (e.g. API keys).
        Uses hmac.compare_digest to prevent timing side-channel attacks.
        Safely handles None inputs.
        """
        val_a = (a or "").encode("utf-8")
        val_b = (b or "").encode("utf-8")
        return hmac.compare_digest(val_a, val_b)

