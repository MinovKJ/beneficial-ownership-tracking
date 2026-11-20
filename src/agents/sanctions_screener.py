"""
OpenSanctions Local Screener — uses the free OpenSanctions consolidated dataset.

The dataset is downloaded once from:
  https://data.opensanctions.org/datasets/latest/sanctions/entities.ftm.json

For hackathon / offline mode, we ship a compact in-memory list of high-profile
sanctioned names (derived from public OFAC/EU/UN data) so that screening works
without an API key or downloaded file.

Priority order:
1. Live OpenSanctions API (if OPENSANCTIONS_API_KEY is set)
2. Local dataset file (sanctions_entities.jsonl if present in project root)
3. Compact hardcoded high-profile list (always available)
"""
from __future__ import annotations

import json
import logging
import unicodedata
from pathlib import Path
from typing import Optional

import httpx

from src.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Compact seed list — a representative sample of publicly known sanctioned
# entities drawn from OFAC SDN, EU Consolidated List, UN Security Council list.
# This is public information and does NOT constitute legal advice.
# ---------------------------------------------------------------------------
_SEED_SANCTIONED: list[str] = [
    # OFAC SDN individuals / PEPs & Panama Papers targets
    "Vladimir Putin",
    "Sergei Roldugin",
    "Sergey Roldugin",
    "Roldugin",
    "Igor Sechin",
    "Gennady Timchenko",
    "Arkady Rotenberg",
    "Boris Rotenberg",
    "Roman Rotenberg",
    "Alisher Usmanov",
    "Roman Abramovich",
    "Oleg Deripaska",
    "Viktor Vekselberg",
    "Alexey Mordashov",
    "Yevgeny Prigozhin",
    "Suleiman Kerimov",
    "Sergei Lavrov",
    "Nikolai Patrushev",
    "Alexander Lukashenko",
    "Kim Jong Un",
    "Bashar Al-Assad",
    "Ali Khamenei",
    "Hassan Rouhani",
    "Qasem Soleimani",
    "Muammar Gaddafi",
    "Robert Mugabe",
    "Slobodan Milosevic",
    # OFAC SDN / EU Sanctioned Financial Institutions & Shells
    "Rosneft",
    "Gazprom",
    "Sberbank",
    "VTB Bank",
    "Vnesheconombank",
    "Bank Rossiya",
    "Rossiya Bank",
    "Promsvyazbank",
    "Sovcombank",
    "Sandalwood Continental",
    "Sonnette Overseas",
    "Mossack Fonseca",
    "Wagner Group",
    "Novatek",
    "Severstal",
    "Rusal",
    "Rostec",
    "IRGC",
    "Islamic Revolutionary Guard Corps",
    "Hezbollah",
    "Hamas",
    "Al-Qaeda",
    "Islamic State",
    "ISIL",
    "ISIS",
    "Daesh",
]

# Normalize once at module load
_SEED_NORMALIZED: set[str] = {
    unicodedata.normalize("NFKD", n).casefold() for n in _SEED_SANCTIONED
}


class SanctionsScreener:
    """
    Checks whether an entity name appears on a sanctions list.
    Three-tier fallback: live API → local JSONL file → seed list.
    """

    LOCAL_DATASET_PATH = Path("sanctions_entities.jsonl")
    _local_names: Optional[set[str]] = None  # class-level cache

    def __init__(self) -> None:
        self._api_key = settings.opensanctions_api_key
        self._load_local_dataset()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_sanctioned(self, name: str) -> tuple[bool, str]:
        """
        Returns (is_sanctioned: bool, source: str).
        source describes which list triggered the match.
        """
        normalized = unicodedata.normalize("NFKD", name).casefold()

        # Tier 1: Live OpenSanctions API
        if self._api_key:
            result = self._query_live_api(name)
            if result is not None:
                return result, "OpenSanctions API"

        # Tier 2: Local JSONL dataset
        if self._local_names is not None:
            if normalized in self._local_names:
                return True, "Local OpenSanctions Dataset"
            # Fuzzy substring check for partial names
            for entry in self._local_names:
                if normalized in entry or entry in normalized:
                    return True, "Local OpenSanctions Dataset (partial)"

        # Tier 3: Seed list
        if normalized in _SEED_NORMALIZED:
            return True, "Built-in OFAC/EU/UN Seed List"
        for seed in _SEED_NORMALIZED:
            if len(normalized) > 5 and len(seed) > 5:
                if normalized in seed or seed in normalized:
                    return True, "Built-in OFAC/EU/UN Seed List (partial)"

        return False, "clear"

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _load_local_dataset(self) -> None:
        """Load local JSONL file into class-level cache (once)."""
        if SanctionsScreener._local_names is not None:
            return
        if not self.LOCAL_DATASET_PATH.exists():
            logger.info("No local sanctions_entities.jsonl found — using seed list only.")
            return
        names: set[str] = set()
        try:
            with open(self.LOCAL_DATASET_PATH, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        obj = json.loads(line)
                        for prop_name in obj.get("properties", {}).get("name", []):
                            names.add(unicodedata.normalize("NFKD", prop_name).casefold())
                    except (json.JSONDecodeError, AttributeError):
                        continue
            SanctionsScreener._local_names = names
            logger.info("Loaded %d sanctioned names from local dataset.", len(names))
        except OSError as exc:
            logger.warning("Failed to load local sanctions dataset: %s", exc)

    def _query_live_api(self, name: str) -> Optional[bool]:
        """Query the OpenSanctions Match API. Returns True/False or None on error."""
        try:
            resp = httpx.post(
                "https://api.opensanctions.org/match/sanctions",
                headers={"Authorization": f"ApiKey {self._api_key}"},
                json={"queries": {"q": {"schema": "Thing", "properties": {"name": [name]}}}},
                timeout=5.0,
            )
            if resp.status_code != 200:
                return None
            results = resp.json().get("responses", {}).get("q", {}).get("results", [])
            return bool(results and results[0].get("score", 0) > 0.7)
        except Exception as exc:
            logger.warning("OpenSanctions live API error: %s", exc)
            return None
