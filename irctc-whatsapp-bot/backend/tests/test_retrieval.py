"""Tests for SQLRetriever, VectorRetriever, and HybridRetrievalEngine."""
from __future__ import annotations

import pytest

from app.chatbot.intent_detector import IntentCategory
from app.chatbot.retrieval_engine import HybridRetrievalEngine
from app.chatbot.sql_retriever import SQLRetriever
from app.chatbot.vector_retriever import VectorRetriever


@pytest.mark.asyncio
async def test_sql_retriever_filters_by_package_id():
    retriever = SQLRetriever(mock_mode=True)
    goa_prices = await retriever.get_prices("pkg-goa-001")
    assert len(goa_prices) > 0
    assert all(p["package_id"] == "pkg-goa-001" for p in goa_prices)
    assert any(p["amount"] == 15000.0 for p in goa_prices)

    day1 = await retriever.get_itinerary("pkg-goa-001", day_number=1)
    assert len(day1) == 1
    assert day1[0]["day_number"] == 1


@pytest.mark.asyncio
async def test_cross_package_isolation():
    retriever = SQLRetriever(mock_mode=True)
    goa_prices = await retriever.get_prices("pkg-goa-001")
    kashi_prices = await retriever.get_prices("pkg-kashi-001")

    goa_amounts = {p["amount"] for p in goa_prices}
    kashi_amounts = {p["amount"] for p in kashi_prices}
    assert 15000.0 in goa_amounts
    assert 14500.0 in kashi_amounts
    assert 14500.0 not in goa_amounts
    assert 15000.0 not in kashi_amounts

    goa_hotels = await retriever.get_accommodation("pkg-goa-001")
    kashi_hotels = await retriever.get_accommodation("pkg-kashi-001")
    assert all("Kashi" not in h["hotel_name"] for h in goa_hotels)
    assert all("Goa" not in h["hotel_name"] for h in kashi_hotels)


@pytest.mark.asyncio
async def test_vector_retriever_mock_mode():
    vr = VectorRetriever(mock_mode=True)
    vec = await vr.embed_query("Goa beaches and hotels")
    assert len(vec) == 1536

    chunks = await vr.semantic_search("beaches waterfalls", package_id="pkg-goa-001", top_k=3)
    assert len(chunks) > 0
    assert all(c["package_id"] == "pkg-goa-001" for c in chunks)
    assert any("Goa" in c["chunk_text"] for c in chunks)

    # Unknown package returns empty list without error
    empty = await vr.semantic_search("beaches", package_id="unknown-pkg")
    assert empty == []


@pytest.mark.asyncio
async def test_hybrid_retrieval_combines_results():
    engine = HybridRetrievalEngine(mock_mode=True)

    pricing_res = await engine.retrieve(
        intent=IntentCategory.PRICING,
        package_id="pkg-goa-001",
        query="What is the price of Goa tour?",
    )
    assert pricing_res.has_data is True
    assert pricing_res.package_id == "pkg-goa-001"
    assert "prices" in pricing_res.structured_data
    assert len(pricing_res.sources) > 0

    policy_res = await engine.retrieve(
        intent=IntentCategory.BOOKING_POLICIES,
        package_id="pkg-goa-001",
        query="What is the cancellation policy and ID proof?",
    )
    assert policy_res.has_data is True
    assert "cancellation_policy" in policy_res.structured_data
    assert len(policy_res.chunks) > 0

    missing_res = await engine.retrieve(
        intent=IntentCategory.PRICING,
        package_id="non-existent-pkg",
        query="price?",
    )
    assert missing_res.has_data is False
