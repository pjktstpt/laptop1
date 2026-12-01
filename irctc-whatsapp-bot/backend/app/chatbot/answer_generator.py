"""Answer generator using verified retrieval results (rule-based in mock mode, OpenAI in live mode)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import structlog

from app.chatbot.intent_detector import IntentCategory, IntentResult
from app.chatbot.prompt_templates import (
    NO_INFO_TEMPLATE,
    SYSTEM_PROMPT,
    get_prompt_template,
)
from app.chatbot.retrieval_engine import RetrievalResult
from app.config import get_settings

logger = structlog.get_logger(__name__)

MAX_WHATSAPP_CHARS = 4096


@dataclass
class GeneratedAnswer:
    text: str
    sources: List[Dict[str, Any]] = field(default_factory=list)
    package_id: Any = None
    model_used: str = "mock-rule-based"
    tokens_used: int = 0


class AnswerGenerator:
    """Generates grounded answers strictly from verified RetrievalResult data."""

    def __init__(
        self,
        mock_mode: Optional[bool] = None,
        openai_client: Any = None,
    ) -> None:
        settings = get_settings()
        self.mock_mode = settings.mock_mode if mock_mode is None else mock_mode
        self.openai_client = openai_client
        self.model = settings.openai_model
        self.temperature = settings.openai_temperature
        self.max_tokens = min(settings.openai_max_tokens, 1024)

    @staticmethod
    def _intent_name(intent: Any) -> str:
        if isinstance(intent, IntentResult):
            return intent.category.value
        if isinstance(intent, IntentCategory):
            return intent.value
        return str(intent or IntentCategory.UNKNOWN.value).upper()

    @staticmethod
    def _format_sources(sources: List[Dict[str, Any]]) -> str:
        if not sources:
            return "Official package records"
        parts: List[str] = []
        for s in sources[:5]:
            section = s.get("section", "Document")
            page = s.get("page")
            parts.append(f"{section} (Page {page})" if page else str(section))
        return ", ".join(parts)

    async def generate(
        self,
        intent: Any,
        retrieval_result: RetrievalResult,
        query: str,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
    ) -> GeneratedAnswer:
        """Generate an answer grounded exclusively in retrieval_result."""
        intent_name = self._intent_name(intent)
        pkg_name = retrieval_result.package_name or str(retrieval_result.package_id or "selected package")

        if not retrieval_result.has_data:
            fallback_text = NO_INFO_TEMPLATE.format(
                field=intent_name.lower().replace("_", " "),
                package_name=pkg_name,
            )
            return GeneratedAnswer(
                text=fallback_text[:MAX_WHATSAPP_CHARS],
                sources=[],
                package_id=retrieval_result.package_id,
                model_used="no-data-fallback",
                tokens_used=0,
            )

        if not self.mock_mode and self.openai_client is not None:
            return await self._generate_openai(
                intent_name=intent_name,
                retrieval_result=retrieval_result,
                query=query,
                conversation_history=conversation_history or [],
            )

        text = self._generate_rule_based(intent_name, retrieval_result)
        return GeneratedAnswer(
            text=text[:MAX_WHATSAPP_CHARS],
            sources=retrieval_result.sources,
            package_id=retrieval_result.package_id,
            model_used="mock-rule-based",
            tokens_used=0,
        )

    async def _generate_openai(
        self,
        intent_name: str,
        retrieval_result: RetrievalResult,
        query: str,
        conversation_history: List[Dict[str, Any]],
    ) -> GeneratedAnswer:
        pkg_name = retrieval_result.package_name or str(retrieval_result.package_id)
        template = get_prompt_template(intent_name)
        retrieved_payload = {
            "structured_data": retrieval_result.structured_data,
            "document_excerpts": [
                {
                    "section": c.get("section_name"),
                    "page": c.get("page_number"),
                    "text": c.get("chunk_text"),
                }
                for c in retrieval_result.chunks
            ],
        }
        user_prompt = template.format(
            package_name=pkg_name,
            query=query,
            retrieved_data=json.dumps(retrieved_payload, ensure_ascii=False, indent=2),
            source_reference=self._format_sources(retrieval_result.sources),
        )

        messages: List[Dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        for turn in conversation_history[-5:]:
            if turn.get("user"):
                messages.append({"role": "user", "content": str(turn["user"])})
            if turn.get("bot"):
                messages.append({"role": "assistant", "content": str(turn["bot"])})
        messages.append({"role": "user", "content": user_prompt})

        try:
            resp = self.openai_client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            content = (resp.choices[0].message.content or "").strip()
            tokens = getattr(getattr(resp, "usage", None), "total_tokens", 0) or 0
            if not content:
                content = self._generate_rule_based(intent_name, retrieval_result)
            return GeneratedAnswer(
                text=content[:MAX_WHATSAPP_CHARS],
                sources=retrieval_result.sources,
                package_id=retrieval_result.package_id,
                model_used=self.model,
                tokens_used=int(tokens),
            )
        except Exception as exc:
            logger.error("OpenAI generation failed, using grounded rule-based fallback", error=str(exc))
            fallback = self._generate_rule_based(intent_name, retrieval_result)
            return GeneratedAnswer(
                text=fallback[:MAX_WHATSAPP_CHARS],
                sources=retrieval_result.sources,
                package_id=retrieval_result.package_id,
                model_used="fallback-rule-based",
                tokens_used=0,
            )

    def _generate_rule_based(
        self, intent_name: str, retrieval_result: RetrievalResult
    ) -> str:
        pkg_name = retrieval_result.package_name or f"Package {retrieval_result.package_id}"
        sd = retrieval_result.structured_data
        lines: List[str] = [f"*{pkg_name}*"]

        if intent_name == IntentCategory.PRICING.value and sd.get("prices"):
            lines.append("\n*Tariff / Pricing:*")
            for p in sd["prices"]:
                label = p.get("occupancy_type") or p.get("price_type", "Standard")
                amt = p.get("amount", 0)
                curr = p.get("currency", "INR")
                amt_str = f"{int(amt):,}" if float(amt).is_integer() else f"{amt:,.2f}"
                note = f" ({p['notes']})" if p.get("notes") else ""
                lines.append(f"• {label}: {curr} {amt_str}{note}")
            if sd.get("departure_dates"):
                dates = ", ".join(d["departure_date"] for d in sd["departure_dates"][:5])
                lines.append(f"\n*Upcoming Departures:* {dates}")

        elif intent_name == IntentCategory.ITINERARY.value and sd.get("itinerary"):
            lines.append("\n*Itinerary:*")
            for day in sd["itinerary"]:
                acts = ", ".join(day.get("activities") or [])
                hotel = f" | Stay: {day['hotel_name']}" if day.get("hotel_name") else ""
                lines.append(f"• *Day {day['day_number']} ({day.get('destination', '')}):* {acts}{hotel}")

        elif intent_name == IntentCategory.ACCOMMODATION.value and sd.get("accommodation"):
            lines.append("\n*Accommodation Details:*")
            for acc in sd["accommodation"]:
                cat = f" ({acc['hotel_category']})" if acc.get("hotel_category") else ""
                nights = f" - {acc['num_nights']} nights" if acc.get("num_nights") else ""
                lines.append(f"• {acc.get('city', '')}: *{acc.get('hotel_name', '')}*{cat} | {acc.get('room_type', '')}{nights}")

        elif intent_name == IntentCategory.TRANSPORTATION.value and sd.get("transport"):
            lines.append("\n*Transportation Details:*")
            for tr in sd["transport"]:
                lines.append(
                    f"• {tr.get('transport_type', '').title()}: {tr.get('train_number', '')} {tr.get('train_name', '')} "
                    f"({tr.get('boarding_station', '')} -> {tr.get('deboarding_station', '')}, "
                    f"{tr.get('departure_time', '')}-{tr.get('arrival_time', '')}, {tr.get('class_type', '')})"
                )

        elif intent_name == IntentCategory.MEALS.value and sd.get("meals"):
            lines.append("\n*Meal Details:*")
            for m in sd["meals"]:
                lines.append(f"• {m.get('meal_type', '').title()}: {m.get('description', '')}")

        elif intent_name == IntentCategory.INCLUSIONS_EXCLUSIONS.value:
            if sd.get("inclusions"):
                lines.append("\n*Inclusions:*")
                for inc in sd["inclusions"]:
                    lines.append(f"• {inc['item_description']}")
            if sd.get("exclusions"):
                lines.append("\n*Exclusions:*")
                for exc in sd["exclusions"]:
                    lines.append(f"• {exc['item_description']}")

        elif intent_name == IntentCategory.BOOKING_POLICIES.value:
            if sd.get("cancellation_policy"):
                lines.append("\n*Cancellation Policy:*")
                for cp in sd["cancellation_policy"]:
                    lines.append(f"• {cp.get('description') or str(cp.get('charge_percentage')) + '%'}")
            if sd.get("departure_dates"):
                lines.append("\n*Booking Deadlines:*")
                for dd in sd["departure_dates"][:3]:
                    lines.append(f"• Departure {dd['departure_date']}: Book by {dd.get('booking_deadline', 'N/A')}")
            for ch in retrieval_result.chunks[:2]:
                lines.append(f"\n{ch['chunk_text']}")

        else:
            for ch in retrieval_result.chunks[:3]:
                lines.append(f"\n• {ch['chunk_text']}")
            if sd.get("prices"):
                first_price = sd["prices"][0]
                amt = first_price.get("amount", 0)
                amt_str = f"{int(amt):,}" if float(amt).is_integer() else f"{amt:,.2f}"
                lines.append(f"\n*Starting Price:* {first_price.get('currency', 'INR')} {amt_str} ({first_price.get('occupancy_type', first_price.get('price_type', ''))})")
            if sd.get("itinerary"):
                lines.append(f"*Duration:* {len(sd['itinerary'])} Day(s) covered in itinerary")

        lines.append(f"\n_Source: {self._format_sources(retrieval_result.sources)}_")
        return "\n".join(lines)
