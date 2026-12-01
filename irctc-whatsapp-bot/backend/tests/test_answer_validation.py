"""Tests for AnswerGenerator and AnswerValidator."""
from __future__ import annotations

import pytest

from app.chatbot.answer_generator import AnswerGenerator, GeneratedAnswer
from app.chatbot.answer_validator import AnswerValidator
from app.chatbot.intent_detector import IntentCategory
from app.chatbot.retrieval_engine import HybridRetrievalEngine


@pytest.mark.asyncio
async def test_valid_answer_passes():
    engine = HybridRetrievalEngine(mock_mode=True)
    retrieval = await engine.retrieve(
        intent=IntentCategory.PRICING,
        package_id="pkg-goa-001",
        query="What is the price for Goa?",
    )
    generator = AnswerGenerator(mock_mode=True)
    answer = await generator.generate(
        intent=IntentCategory.PRICING,
        retrieval_result=retrieval,
        query="What is the price for Goa?",
    )

    validator = AnswerValidator(mock_mode=True)
    result = validator.validate(answer, retrieval, expected_package_id="pkg-goa-001")
    assert result.is_valid is True
    assert result.issues == []
    assert result.confidence == 1.0


@pytest.mark.asyncio
async def test_answer_wrong_package_id_fails():
    engine = HybridRetrievalEngine(mock_mode=True)
    retrieval = await engine.retrieve(
        intent=IntentCategory.PRICING,
        package_id="pkg-goa-001",
        query="What is the price?",
    )
    bad_answer = GeneratedAnswer(
        text="Kashi Yatra Pilgrimage costs ₹14,500.",
        sources=retrieval.sources,
        package_id="pkg-kashi-001",
    )
    validator = AnswerValidator(mock_mode=True)
    result = validator.validate(bad_answer, retrieval, expected_package_id="pkg-goa-001")
    assert result.is_valid is False
    assert any("mismatch" in issue.lower() or "leakage" in issue.lower() for issue in result.issues)


@pytest.mark.asyncio
async def test_answer_with_fabricated_price_fails():
    engine = HybridRetrievalEngine(mock_mode=True)
    retrieval = await engine.retrieve(
        intent=IntentCategory.PRICING,
        package_id="pkg-goa-001",
        query="What is the price?",
    )
    hallucinated = GeneratedAnswer(
        text="Goa Beach Paradise special price is ₹99,999 per person.",
        sources=retrieval.sources,
        package_id="pkg-goa-001",
    )
    validator = AnswerValidator(mock_mode=True)
    result = validator.validate(hallucinated, retrieval, expected_package_id="pkg-goa-001")
    assert result.is_valid is False
    assert any("99999" in issue for issue in result.issues)


@pytest.mark.asyncio
async def test_mock_mode_validation_handles_plain_string():
    engine = HybridRetrievalEngine(mock_mode=True)
    retrieval = await engine.retrieve(
        intent=IntentCategory.PRICING,
        package_id="pkg-goa-001",
        query="price",
    )
    validator = AnswerValidator(mock_mode=True)
    ok = validator.validate("Double sharing price is ₹15,000.", retrieval, expected_package_id="pkg-goa-001")
    assert ok.is_valid is True
