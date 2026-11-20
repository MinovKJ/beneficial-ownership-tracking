import difflib
import logging
import math
import re
import unicodedata
from typing import List, Tuple, Optional, Dict

from src.core.models import Entity, EntityType

logger = logging.getLogger(__name__)


class EntityResolutionAgent:
    """
    Reconciles disparate entity records across registries and transliterations.

    Resolution strategy (layered, most-precise first):
      1. Exact match after normalization
      2. Token-set overlap (order-insensitive name parts)
      3. difflib SequenceMatcher (character-level similarity)

    When google-genai is available and a GOOGLE_API_KEY is configured, an
    optional fourth pass uses text-embedding-004 for semantic/multilingual
    matching — covering Arabic, Cyrillic, CJK, and other transliteration cases
    that string similarity cannot handle. Falls back to string-only silently.
    """

    # Corporate legal suffixes to strip during name normalisation.
    # IMPORTANT: suffixes are stripped only when preceded by a space or at word
    # boundary — but short patterns like \bco\b, \bab\b, \bag\b are intentionally
    # excluded here because they are also common components of personal names and
    # place names (e.g. "Marco", "Abbot", "Aga"), causing false stripping.
    # Only unambiguous corporate designators are included.
    CORPORATE_SUFFIXES = [
        r"\bltd\b", r"\blimited\b", r"\bincorporated\b",
        r"\bcorporation\b", r"\bllc\b", r"\bgmbh\b", r"\bplc\b",
        r"\bsarl\b", r"\bpte\b", r"\bcompany\b",
        # Shorter forms only when followed by end-of-string or punctuation to
        # avoid false matches inside longer words.
        r"\binc\b(?=[\s,.]|$)",
        r"\bcorp\b(?=[\s,.]|$)",
        r"\bsa\b(?=[\s,.]|$)",
        r"\bnv\b(?=[\s,.]|$)",
        r"\bbv\b(?=[\s,.]|$)",
        r"\bsrl\b(?=[\s,.]|$)",
        r"\bspa\b(?=[\s,.]|$)",
    ]

    # Pre-compiled single alternation regex for corporate suffixes to replace O(N x M) loops
    _COMPILED_CORPORATE_SUFFIXES = re.compile(
        "|".join(f"(?:{p})" for p in CORPORATE_SUFFIXES),
        flags=re.IGNORECASE,
    )

    # Maximum character length to guard against O(N^2) difflib SequenceMatcher DoS
    MAX_SIMILARITY_STR_LEN = 512

    def __init__(self, confidence_threshold: float = 0.85):
        self.confidence_threshold = confidence_threshold
        self._embedding_client = None
        # Session-scoped vector cache: avoids redundant API calls for the same name
        # across multiple match_canonical() calls during one investigation.
        self._embedding_cache: dict[str, list[float]] = {}
        self._init_embedding_client()

    # ------------------------------------------------------------------
    # Embedding client (optional — semantic/multilingual matching)
    # ------------------------------------------------------------------

    def _init_embedding_client(self) -> None:
        """
        Attempts to initialise a Google GenAI client for text-embedding-004.
        Fails silently so the agent works offline / without credentials.
        """
        try:
            from src.config import settings
            if not settings.google_api_key:
                return
            from google import genai  # type: ignore
            self._embedding_client = genai.Client(api_key=settings.google_api_key)
            logger.info("EntityResolutionAgent: semantic embedding client initialised (%s).", settings.embedding_model)
        except Exception as exc:
            logger.debug("EntityResolutionAgent: semantic embeddings unavailable (%s). Using string similarity only.", exc)

    def _get_embedding(self, text: str) -> Optional[List[float]]:
        """Returns an embedding vector for the given text, or None on failure.
        Results are cached per session keyed on the normalized form to avoid redundant
        API round-trips for the same name in different cases or punctuation variants."""
        if not self._embedding_client:
            return None
        cache_key = self.normalize_name(text)
        if cache_key in self._embedding_cache:
            return self._embedding_cache[cache_key]
        try:
            from src.config import settings
            emb_model = getattr(settings, "embedding_model", "gemini-embedding-2")
            response = self._embedding_client.models.embed_content(
                model=emb_model,
                contents=text,
            )
            vec = response.embeddings[0].values
            if len(self._embedding_cache) >= 1000:
                try:
                    first_k = next(iter(self._embedding_cache))
                    del self._embedding_cache[first_k]
                except (StopIteration, KeyError):
                    pass
            self._embedding_cache[cache_key] = vec
            return vec
        except Exception as exc:
            logger.debug("Embedding call failed for '%s': %s", text, exc)
            return None
            logger.debug("Embedding call failed for '%s': %s", text, exc)
            return None

    @staticmethod
    def _cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
        """Fast cosine similarity between two equal-length float vectors with numpy acceleration and math.fsum fallback."""
        try:
            import numpy as np
            a = np.asarray(vec_a, dtype=np.float32)
            b = np.asarray(vec_b, dtype=np.float32)
            denom = float(np.linalg.norm(a) * np.linalg.norm(b))
            if denom == 0.0:
                return 0.0
            return float(np.dot(a, b) / denom)
        except ImportError:
            dot = math.fsum(a * b for a, b in zip(vec_a, vec_b))
            norm_a = math.fsum(a * a for a in vec_a) ** 0.5
            norm_b = math.fsum(b * b for b in vec_b) ** 0.5
            if norm_a == 0 or norm_b == 0:
                return 0.0
            return dot / (norm_a * norm_b)

    def _batch_get_embeddings(self, texts: List[str]) -> Dict[str, List[float]]:
        """Batch fetches embeddings for texts, leveraging the normalized-key cache to minimize round-trips."""
        if not self._embedding_client or not texts:
            return {}
        # Map raw text -> normalized cache key
        norm_map = {t: self.normalize_name(t) for t in texts}
        missing = [t for t in texts if norm_map[t] not in self._embedding_cache]
        if missing:
            try:
                from src.config import settings
                emb_model = getattr(settings, "embedding_model", "gemini-embedding-2")
                response = self._embedding_client.models.embed_content(
                    model=emb_model,
                    contents=missing,
                )
                for text, emb in zip(missing, response.embeddings):
                    vec = emb.values
                    cache_key = norm_map[text]
                    if len(self._embedding_cache) >= 1000:
                        try:
                            first_k = next(iter(self._embedding_cache))
                            del self._embedding_cache[first_k]
                        except (StopIteration, KeyError):
                            pass
                    self._embedding_cache[cache_key] = vec
            except Exception as exc:
                logger.debug("Batch embedding call failed: %s; falling back to sequential fetch", exc)
                for t in missing:
                    self._get_embedding(t)
        return {t: self._embedding_cache[norm_map[t]] for t in texts if norm_map[t] in self._embedding_cache}

    # ------------------------------------------------------------------
    # Text normalisation
    # ------------------------------------------------------------------

    def normalize_name(self, name: str) -> str:
        """
        Normalises entity names:
          - Unicode NFC normalisation (handles composed/decomposed chars)
          - Strip corporate legal suffixes using compiled alternation regex
          - Remove punctuation, collapse whitespace, lowercase
        """
        # Unicode normalisation — important for multilingual names
        name = unicodedata.normalize("NFC", name)
        name = name.lower().strip()

        # Single regex substitution
        name = self._COMPILED_CORPORATE_SUFFIXES.sub("", name)

        name = re.sub(r"[^\w\s]", "", name)
        return " ".join(name.split())

    # ------------------------------------------------------------------
    # Similarity computation
    # ------------------------------------------------------------------

    def compute_similarity(self, name_a: str, name_b: str) -> float:
        """
        Computes a normalised similarity score [0.0–1.0] between two entity names.
        Uses string-based metrics; call match_canonical() for embedding support.
        """
        norm_a = self.normalize_name(name_a)
        norm_b = self.normalize_name(name_b)

        if not norm_a or not norm_b:
            return 0.0

        # Guard against O(N^2) complexity with overly long strings
        norm_a = norm_a[:self.MAX_SIMILARITY_STR_LEN]
        norm_b = norm_b[:self.MAX_SIMILARITY_STR_LEN]

        # Pass 1: exact match after normalization
        if norm_a == norm_b:
            return 1.0

        # Pass 1b: Check for numeric or series token divergence.
        # Entities like "Apex Holdings 1" vs "Apex Holdings 2" are distinct corporate vehicles.
        # If numbers present in normalized names differ, do not merge.
        nums_a = set(re.findall(r"\b\d+\b", norm_a))
        nums_b = set(re.findall(r"\b\d+\b", norm_b))
        if nums_a != nums_b:
            return 0.0

        # Pass 2: token-set overlap (order-insensitive — handles "Smith, John A." vs "John A. Smith")
        tokens_a = set(norm_a.split())
        tokens_b = set(norm_b.split())
        if tokens_a and tokens_b:
            token_overlap = len(tokens_a & tokens_b) / max(len(tokens_a), len(tokens_b))
        else:
            token_overlap = 0.0

        # Pass 3: character-level sequence similarity
        seq_ratio = difflib.SequenceMatcher(None, norm_a, norm_b).ratio()

        return max(seq_ratio, token_overlap)

    # ------------------------------------------------------------------
    # Canonical matching
    # ------------------------------------------------------------------

    def match_canonical(
        self,
        candidate_name: str,
        existing_entities: List[Entity],
        candidate_type: Optional[EntityType] = None,
    ) -> Tuple[Optional[Entity], float]:
        """
        Compares a candidate name against existing canonical entities and their aliases.

        Steps:
          1. Type compatibility: A Company cannot match an Individual, and vice versa.
          2. String-similarity pass over all compatible entities and aliases.
          3. If string score is below threshold AND embedding client is available:
             Only compare embeddings if there is at least minimal character/token overlap
             (similarity >= 0.25). This prevents topical language model false positives
             (e.g. merging a tech parent company with an executive from the same firm).

        Returns: (matching_entity, confidence_score) if above threshold, else (None, best_score).
        """
        best_match: Optional[Entity] = None
        highest_score = 0.0

        # Enforce strict entity type separation: Company != Individual
        compatible_entities = existing_entities
        if candidate_type and candidate_type != EntityType.UNKNOWN:
            compatible_entities = [
                e for e in existing_entities
                if e.entity_type == candidate_type or e.entity_type == EntityType.UNKNOWN
            ]

        for entity in compatible_entities:
            for name_to_check in [entity.name] + list(entity.aliases):
                score = self.compute_similarity(candidate_name, name_to_check)
                if score > highest_score:
                    highest_score = score
                    best_match = entity

        # String similarity matched — return early
        if highest_score >= self.confidence_threshold:
            return best_match, highest_score

        # Semantic embedding pass for multilingual / transliteration cases
        # Crucial guard: Never merge based solely on semantic embedding if string similarity is < 0.25.
        if self._embedding_client and compatible_entities:
            target_names = list(
                dict.fromkeys(
                    name_to_check
                    for entity in compatible_entities
                    for name_to_check in [entity.name] + list(entity.aliases)
                )
            )
            vectors = self._batch_get_embeddings([candidate_name] + target_names)
            candidate_vec = vectors.get(candidate_name)
            if candidate_vec:
                for entity in compatible_entities:
                    for name_to_check in [entity.name] + list(entity.aliases):
                        str_sim = self.compute_similarity(candidate_name, name_to_check)
                        if str_sim < 0.25:
                            continue
                        entity_vec = vectors.get(name_to_check)
                        if entity_vec:
                            sem_score = self._cosine_similarity(candidate_vec, entity_vec)
                            if sem_score > highest_score:
                                highest_score = sem_score
                                best_match = entity

        if highest_score >= self.confidence_threshold:
            return best_match, highest_score

        return None, highest_score
