"""Tests for PackageMatcher and package matching behavior."""
from __future__ import annotations

from app.chatbot.package_matcher import PackageMatcher


def test_mock_packages_load_correctly():
    matcher = PackageMatcher(mock_mode=True)
    packages = matcher._get_all_packages()
    assert len(packages) >= 5
    codes = {p["package_code"] for p in packages}
    assert "GOA-001" in codes
    assert "KER-002" in codes


def test_exact_code_match():
    matcher = PackageMatcher(mock_mode=True)
    result = matcher.exact_code_match("goa-001")
    assert result.has_match is True
    assert result.confidence == 1.0
    assert result.match_strategy == "exact_code"
    assert result.single_match is not None
    assert result.single_match["package_code"] == "GOA-001"

    direct = matcher.match("GOA-001")
    assert direct.has_match is True
    assert direct.single_match["package_code"] == "GOA-001"


def test_fuzzy_name_match_goa():
    matcher = PackageMatcher(mock_mode=True)
    result = matcher.fuzzy_name_match("goa")
    assert result.has_match is True
    assert result.needs_clarification is False
    assert result.single_match is not None
    assert "goa" in result.single_match["name"].lower()

    match_res = matcher.match("goa")
    assert match_res.has_match is True
    assert match_res.single_match["package_code"] == "GOA-001"


def test_ambiguous_query_triggers_clarification():
    matcher = PackageMatcher(mock_mode=True)
    matcher._mock_packages = [
        {"id": 10, "package_code": "GOA-010", "name": "Goa Beach Express", "destination": "goa", "duration_days": 4, "base_price": 12000},
        {"id": 11, "package_code": "GOA-011", "name": "Goa Beach Luxury", "destination": "goa", "duration_days": 5, "base_price": 24000},
    ]
    result = matcher.match("goa", entities={"destination": "goa"})
    assert result.needs_clarification is True
    assert len(result.matched_packages) == 2
    assert result.clarification_message is not None


def test_no_match_returns_empty_with_clarification():
    matcher = PackageMatcher(mock_mode=True)
    result = matcher.match("Antarctica Penguin Expedition XYZ")
    assert result.has_match is False
    assert result.matched_packages == []
    assert result.needs_clarification is True


def test_session_package_context_retained():
    matcher = PackageMatcher(mock_mode=True)
    result = matcher.match("What is the price?", session_package_id=2)
    assert result.has_match is True
    assert result.match_strategy == "session"
    assert result.single_match["package_code"] == "KER-002"
