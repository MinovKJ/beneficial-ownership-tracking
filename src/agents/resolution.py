import difflib
import re
from typing import List, Tuple, Optional
from src.core.models import Entity

class EntityResolutionAgent:
    """Reconciles disparate entity records across registries and transliterations."""

    def __init__(self, confidence_threshold: float = 0.85):
        self.confidence_threshold = confidence_threshold

    def normalize_name(self, name: str) -> str:
        """Normalizes entity names by stripping corporate suffixes, punctuation, and casing."""
        name = name.lower().strip()
        # Remove standard corporate legal designations
        suffixes = [
            r"\bltd\b", r"\blimited\b", r"\binc\b", r"\bincorporated\b",
            r"\bcorp\b", r"\bcorporation\b", r"\bsa\b", r"\bllc\b",
            r"\bgmbh\b", r"\bplc\b", r"\bco\b", r"\bcompany\b"
        ]
        for s in suffixes:
            name = re.sub(s, "", name, flags=re.IGNORECASE)
        # Strip extraneous punctuation and whitespace
        name = re.sub(r"[^\w\s]", "", name)
        return " ".join(name.split())

    def compute_similarity(self, name_a: str, name_b: str) -> float:
        """Computes normalized string similarity metric between two names."""
        norm_a = self.normalize_name(name_a)
        norm_b = self.normalize_name(name_b)

        if not norm_a or not norm_b:
            return 0.0

        # Exact match after normalization
        if norm_a == norm_b:
            return 1.0

        # Token set ratio / sequence matcher
        seq = difflib.SequenceMatcher(None, norm_a, norm_b)
        base_ratio = seq.ratio()

        # Token order insensitivity check (e.g. "Smith, John A." vs "John A. Smith")
        tokens_a = set(norm_a.split())
        tokens_b = set(norm_b.split())
        if tokens_a and tokens_b:
            overlap = len(tokens_a.intersection(tokens_b)) / max(len(tokens_a), len(tokens_b))
            return max(base_ratio, overlap)

        return base_ratio

    def match_canonical(self, candidate_name: str, existing_entities: List[Entity]) -> Tuple[Optional[Entity], float]:
        """
        Compares candidate name against existing canonical entities and their aliases.
        Returns: (matching_entity, confidence_score) if above threshold, else (None, 0.0).
        """
        best_match: Optional[Entity] = None
        highest_score = 0.0

        for entity in existing_entities:
            # Check canonical name
            score = self.compute_similarity(candidate_name, entity.name)
            if score > highest_score:
                highest_score = score
                best_match = entity

            # Check known aliases
            for alias in entity.aliases:
                alias_score = self.compute_similarity(candidate_name, alias)
                if alias_score > highest_score:
                    highest_score = alias_score
                    best_match = entity

        if highest_score >= self.confidence_threshold:
            return best_match, highest_score

        return None, highest_score
