"""Hybrid retrieval engine combining SQL structured data and vector chunks."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import structlog

from app.chatbot.intent_detector import IntentCategory, IntentResult
from app.chatbot.sql_retriever import SQLRetriever
from app.chatbot.vector_retriever import VectorRetriever
from app.config import get_settings

logger = structlog.get_logger(__name__)


@dataclass
class RetrievalResult:
    package_id: Any
    package_name: str = ""
    intent: str = ""
    structured_data: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    chunks: List[Dict[str, Any]] = field(default_factory=list)
    sources: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def has_data(self) -> bool:
        return bool(any(self.structured_data.values()) or self.chunks)


class HybridRetrievalEngine:
    """Routes queries to SQL and/or Vector retrieval while enforcing package isolation."""

    def __init__(
        self,
        sql_retriever: Optional[SQLRetriever] = None,
        vector_retriever: Optional[VectorRetriever] = None,
        mock_mode: Optional[bool] = None,
    ) -> None:
        settings = get_settings()
        effective_mock = settings.mock_mode if mock_mode is None else mock_mode
        self.sql_retriever = sql_retriever or SQLRetriever(mock_mode=effective_mock)
        self.vector_retriever = vector_retriever or VectorRetriever(mock_mode=effective_mock)

    @staticmethod
    def _normalize_intent(intent: Any) -> str:
        if isinstance(intent, IntentResult):
            return intent.category.value
        if isinstance(intent, IntentCategory):
            return intent.value
        return str(intent or IntentCategory.UNKNOWN.value).upper()

    @staticmethod
    def _filter_by_package(items: List[Dict[str, Any]], package_id: Any) -> List[Dict[str, Any]]:
        target = str(package_id)
        return [item for item in items if str(item.get("package_id")) == target]

    async def retrieve(
        self,
        intent: Any,
        package_id: Any,
        query: str,
        entities: Optional[Dict[str, Any]] = None,
    ) -> RetrievalResult:
        """Retrieve verified structured records and semantic chunks for a single package."""
        intent_name = self._normalize_intent(intent)
        if package_id is None or package_id == "":
            logger.warning("Retrieval attempted without package_id", intent=intent_name)
            return RetrievalResult(package_id=package_id, intent=intent_name)

        entities = entities or {}
        if isinstance(intent, IntentResult) and not entities:
            entities = intent.extracted_entities

        overview = await self.sql_retriever.get_package_overview(package_id)
        package_name = (overview or {}).get("name", "")

        structured_data: Dict[str, List[Dict[str, Any]]] = {}
        chunks: List[Dict[str, Any]] = []

        if intent_name == IntentCategory.PRICING.value:
            structured_data["prices"] = await self.sql_retriever.get_prices(
                package_id, price_type=entities.get("price_type")
            )
            structured_data["departure_dates"] = await self.sql_retriever.get_departure_dates(package_id)
        elif intent_name == IntentCategory.ITINERARY.value:
            structured_data["itinerary"] = await self.sql_retriever.get_itinerary(
                package_id, day_number=entities.get("day_number")
            )
        elif intent_name == IntentCategory.ACCOMMODATION.value:
            structured_data["accommodation"] = await self.sql_retriever.get_accommodation(package_id)
        elif intent_name == IntentCategory.TRANSPORTATION.value:
            structured_data["transport"] = await self.sql_retriever.get_transport(package_id)
            structured_data["departure_dates"] = await self.sql_retriever.get_departure_dates(package_id)
        elif intent_name == IntentCategory.MEALS.value:
            structured_data["meals"] = await self.sql_retriever.get_meals(package_id)
            structured_data["inclusions"] = await self.sql_retriever.get_inclusions(package_id)
        elif intent_name == IntentCategory.INCLUSIONS_EXCLUSIONS.value:
            structured_data["inclusions"] = await self.sql_retriever.get_inclusions(package_id)
            structured_data["exclusions"] = await self.sql_retriever.get_exclusions(package_id)
        elif intent_name == IntentCategory.BOOKING_POLICIES.value:
            structured_data["cancellation_policy"] = await self.sql_retriever.get_cancellation_policy(package_id)
            structured_data["departure_dates"] = await self.sql_retriever.get_departure_dates(package_id)
            chunks = await self.vector_retriever.semantic_search(query, package_id, top_k=3)
        elif intent_name in (
            IntentCategory.PACKAGE_DISCOVERY.value,
            IntentCategory.SPECIAL_REQUIREMENTS.value,
            IntentCategory.COMPARISON.value,
        ):
            chunks = await self.vector_retriever.semantic_search(query, package_id, top_k=5)
            structured_data["prices"] = await self.sql_retriever.get_prices(package_id)
            structured_data["itinerary"] = await self.sql_retriever.get_itinerary(package_id)
            structured_data["inclusions"] = await self.sql_retriever.get_inclusions(package_id)
        else:
            chunks = await self.vector_retriever.semantic_search(query, package_id, top_k=3)
            structured_data["prices"] = await self.sql_retriever.get_prices(package_id)
            structured_data["itinerary"] = await self.sql_retriever.get_itinerary(package_id)

        # Enforce strict package_id isolation on all outputs
        for key, items in list(structured_data.items()):
            structured_data[key] = self._filter_by_package(items, package_id)
        chunks = self._filter_by_package(chunks, package_id)

        sources = self._build_sources(package_id, package_name, structured_data, chunks)
        return RetrievalResult(
            package_id=package_id,
            package_name=package_name,
            intent=intent_name,
            structured_data=structured_data,
            chunks=chunks,
            sources=sources,
        )

    @staticmethod
    def _build_sources(
        package_id: Any,
        package_name: str,
        structured_data: Dict[str, List[Dict[str, Any]]],
        chunks: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        sources: List[Dict[str, Any]] = []
        seen: set[tuple] = set()

        for section, items in structured_data.items():
            for item in items:
                page = item.get("source_page")
                key = ("sql", section, page)
                if key not in seen:
                    seen.add(key)
                    sources.append(
                        {
                            "package_id": package_id,
                            "package_name": package_name,
                            "type": "structured",
                            "section": section,
                            "page": page,
                        }
                    )

        for chunk in chunks:
            page = chunk.get("page_number")
            section = chunk.get("section_name", "Document")
            key = ("vector", section, page)
            if key not in seen:
                seen.add(key)
                sources.append(
                    {
                        "package_id": package_id,
                        "package_name": package_name,
                        "type": "document",
                        "section": section,
                        "page": page,
                    }
                )

        return sources
