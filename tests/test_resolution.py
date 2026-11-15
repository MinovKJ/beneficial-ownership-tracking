import pytest
from src.agents.resolution import EntityResolutionAgent
from src.core.models import Entity, EntityType

def test_exact_match_after_normalization():
    agent = EntityResolutionAgent()
    assert agent.compute_similarity("Acme Global Limited", "acme global ltd") == 1.0
    assert agent.compute_similarity("Apex Holdings Inc.", "Apex Holdings Corporation") == 1.0

def test_token_order_insensitivity():
    agent = EntityResolutionAgent()
    score = agent.compute_similarity("Smith, John A.", "John A. Smith")
    assert score >= 0.85

def test_series_entities_not_falsely_merged():
    """Series or numbered entities must not be merged despite high sequence similarity."""
    agent = EntityResolutionAgent()
    score = agent.compute_similarity("Apex Holdings 1 Ltd", "Apex Holdings 2 Ltd")
    # Must be 0.0 due to numeric divergence check
    assert score == 0.0

def test_personal_name_tokens_not_truncated():
    """Tokens like 'co' inside personal names must not be prematurely stripped."""
    agent = EntityResolutionAgent()
    norm = agent.normalize_name("Marco Rossi")
    assert "marco" in norm
    assert norm != "mar rossi"

def test_canonical_matching_against_aliases():
    agent = EntityResolutionAgent(confidence_threshold=0.85)
    existing = [
        Entity(
            id="person_johan",
            name="Johan A. Smyth",
            entity_type=EntityType.INDIVIDUAL,
            aliases=["John A. Smith", "J. A. Smyth"]
        )
    ]

    matched, score = agent.match_canonical("John A. Smith", existing)
    assert matched is not None
    assert matched.id == "person_johan"
    assert score >= 0.90
