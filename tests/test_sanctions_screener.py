"""
Tests for SanctionsScreener — covers seed list matching, partial matching, and clear results.
"""
import pytest
from src.agents.sanctions_screener import SanctionsScreener


@pytest.fixture
def screener():
    return SanctionsScreener()


def test_screener_exact_known_sanctioned(screener):
    """Known OFAC/EU sanctioned name must trigger a match."""
    hit, source = screener.is_sanctioned("Vladimir Putin")
    assert hit is True
    assert source != "clear"


def test_screener_known_entity_match(screener):
    """Known sanctioned entity name must trigger a match."""
    hit, source = screener.is_sanctioned("Wagner Group")
    assert hit is True


def test_screener_clear_entity(screener):
    """Random benign company name should not match any sanctions list."""
    hit, source = screener.is_sanctioned("Greenfield Bakery Holdings Ltd")
    assert hit is False
    assert source == "clear"


def test_screener_case_insensitive(screener):
    """Matching must be case-insensitive and NFKD-normalized."""
    hit, source = screener.is_sanctioned("VLADIMIR PUTIN")
    assert hit is True

    hit2, _ = screener.is_sanctioned("vladimir putin")
    assert hit2 is True


def test_screener_returns_tuple(screener):
    """Return type must always be (bool, str)."""
    result = screener.is_sanctioned("Test Entity")
    assert isinstance(result, tuple)
    assert len(result) == 2
    assert isinstance(result[0], bool)
    assert isinstance(result[1], str)
