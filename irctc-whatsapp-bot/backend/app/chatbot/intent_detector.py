"""
Intent Detector for IRCTC Tourism Chatbot.

Classifies user messages into 12 intent categories using keyword matching
(mock mode) or OpenAI classification (production mode).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

try:
    from app.monitoring.logger import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)


class IntentCategory(str, Enum):
    PACKAGE_DISCOVERY = "PACKAGE_DISCOVERY"
    PRICING = "PRICING"
    ITINERARY = "ITINERARY"
    TRANSPORTATION = "TRANSPORTATION"
    ACCOMMODATION = "ACCOMMODATION"
    MEALS = "MEALS"
    INCLUSIONS_EXCLUSIONS = "INCLUSIONS_EXCLUSIONS"
    BOOKING_POLICIES = "BOOKING_POLICIES"
    SPECIAL_REQUIREMENTS = "SPECIAL_REQUIREMENTS"
    COMPARISON = "COMPARISON"
    GREETING = "GREETING"
    UNKNOWN = "UNKNOWN"


@dataclass
class IntentResult:
    category: IntentCategory
    confidence: float
    extracted_entities: dict = field(default_factory=dict)
    raw_query: str = ""

    def to_dict(self) -> dict:
        return {
            "category": self.category.value,
            "confidence": self.confidence,
            "extracted_entities": self.extracted_entities,
            "raw_query": self.raw_query,
        }


# ---------------------------------------------------------------------------
# Keyword rules for mock / fallback classification
# ---------------------------------------------------------------------------

_KEYWORD_RULES: list[tuple[IntentCategory, list[str]]] = [
    (
        IntentCategory.GREETING,
        ["hello", "hi", "hey", "namaste", "good morning", "good afternoon",
         "good evening", "help", "start", "menu"],
    ),
    (
        IntentCategory.PRICING,
        ["price", "cost", "rate", "charge", "fee", "fare", "how much",
         "tariff", "per person", "per head", "package cost", "total cost",
         "cheapest", "expensive", "budget", "affordable"],
    ),
    (
        IntentCategory.ITINERARY,
        ["itinerary", "schedule", "day 1", "day 2", "day by day", "day-wise",
         "plan", "agenda", "programme", "program", "day", "tour plan",
         "what will we do", "activities"],
    ),
    (
        IntentCategory.TRANSPORTATION,
        ["train", "flight", "bus", "transport", "travel", "vehicle",
         "journey", "departure", "arrival", "station", "airport",
         "pickup", "drop", "how to reach", "conveyance", "transfer"],
    ),
    (
        IntentCategory.ACCOMMODATION,
        ["hotel", "accommodation", "stay", "room", "lodge", "hostel",
         "resort", "guesthouse", "night stay", "where will we stay",
         "sleeping", "bed", "check in", "check out"],
    ),
    (
        IntentCategory.MEALS,
        ["meal", "food", "breakfast", "lunch", "dinner", "eat", "cuisine",
         "veg", "non-veg", "vegetarian", "menu", "dining", "restaurant",
         "snack", "refreshment"],
    ),
    (
        IntentCategory.INCLUSIONS_EXCLUSIONS,
        ["included", "included in", "not included", "excluded", "exclusion",
         "inclusion", "covers", "cover", "what's included", "what is included",
         "extra charge", "additional cost", "complimentary"],
    ),
    (
        IntentCategory.BOOKING_POLICIES,
        ["booking", "cancellation", "refund", "policy", "cancel", "reschedule",
         "book", "reserve", "payment", "advance", "deposit", "deadline",
         "last date", "how to book", "registration", "confirm"],
    ),
    (
        IntentCategory.SPECIAL_REQUIREMENTS,
        ["wheelchair", "disability", "senior citizen", "child", "infant",
         "medical", "diet", "allergy", "special need", "elderly",
         "accessibility", "pregnant", "handicap", "divyangjan"],
    ),
    (
        IntentCategory.COMPARISON,
        ["compare", "vs", "versus", "difference", "which is better",
         "best package", "which package", "suggest", "recommend",
         "alternative", "option", "choose"],
    ),
    (
        IntentCategory.PACKAGE_DISCOVERY,
        ["package", "tour", "trip", "destination", "place", "visit",
         "available", "list", "show me", "what packages", "find",
         "search", "looking for", "want to go"],
    ),
]

# Entity extraction patterns
_PATTERNS = {
    "package_code": re.compile(
        r"\b([A-Z]{2,5}-?\d{3,6}|PKG-?\d+|IRCTC-?\w+)\b", re.IGNORECASE
    ),
    "day_number": re.compile(r"\b(?:day\s*)?(\d{1,2})(?:\s*(?:st|nd|rd|th))?\b", re.IGNORECASE),
    "destination": re.compile(
        r"\b(goa|kerala|rajasthan|kashmir|himachal|manali|shimla|ooty|mysore|"
        r"agra|jaipur|delhi|mumbai|bangalore|chennai|kolkata|hyderabad|"
        r"darjeeling|gangtok|andaman|lakshadweep|varanasi|rishikesh|haridwar|"
        r"kedarnath|badrinath|amritsar|golden temple|char dham|tirupati|"
        r"rameswaram|madurai|kodaikanal|munnar|alleppey|coorg|hampi|gokarna)\b",
        re.IGNORECASE,
    ),
    "price_type": re.compile(
        r"\b(single|double|triple|quad|child|adult|per person|per head|"
        r"group|family|couple|sharing|deluxe|standard|premium)\b",
        re.IGNORECASE,
    ),
}


class IntentDetector:
    """
    Detects user intent from natural language messages.

    In mock_mode: uses keyword matching only.
    In production: uses keyword matching as first pass, then OpenAI for
    low-confidence cases.
    """

    def __init__(self, mock_mode: bool = True, openai_client=None):
        self.mock_mode = mock_mode
        self.openai_client = openai_client
        self._openai_model = "gpt-4o"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def detect(self, text: str) -> IntentResult:
        """Classify text into an intent category."""
        text_clean = text.strip()
        result = self._keyword_classify(text_clean)

        if not self.mock_mode and result.confidence < 0.6 and self.openai_client:
            result = self._openai_classify(text_clean, fallback=result)

        result.extracted_entities = self._extract_entities(text_clean)
        result.raw_query = text_clean
        logger.debug(
            "intent_detected",
            category=result.category,
            confidence=result.confidence,
            entities=result.extracted_entities,
        )
        return result

    # ------------------------------------------------------------------
    # Keyword classification
    # ------------------------------------------------------------------

    def _keyword_classify(self, text: str) -> IntentResult:
        text_lower = text.lower()
        scores: dict[IntentCategory, float] = {}

        for category, keywords in _KEYWORD_RULES:
            hits = sum(1 for kw in keywords if kw in text_lower)
            if hits:
                # Score = proportion of text coverage weighted by hits
                scores[category] = hits / len(keywords)

        if not scores:
            return IntentResult(
                category=IntentCategory.UNKNOWN,
                confidence=0.1,
            )

        best_category = max(scores, key=lambda c: scores[c])
        best_score = scores[best_category]

        # Normalise to [0.3, 0.95] range
        confidence = min(0.3 + best_score * 2.0, 0.95)
        return IntentResult(category=best_category, confidence=confidence)

    # ------------------------------------------------------------------
    # OpenAI classification (production)
    # ------------------------------------------------------------------

    def _openai_classify(self, text: str, fallback: IntentResult) -> IntentResult:
        """Classify using OpenAI when keyword match confidence is low."""
        categories = [c.value for c in IntentCategory]
        system_prompt = (
            "You are an intent classifier for an IRCTC tourism chatbot. "
            f"Classify the user message into exactly one of: {', '.join(categories)}. "
            "Respond with JSON: {\"category\": \"<CATEGORY>\", \"confidence\": <0-1>}"
        )
        try:
            response = self.openai_client.chat.completions.create(
                model=self._openai_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text},
                ],
                temperature=0,
                max_tokens=60,
                response_format={"type": "json_object"},
            )
            import json
            data = json.loads(response.choices[0].message.content)
            category = IntentCategory(data.get("category", IntentCategory.UNKNOWN))
            confidence = float(data.get("confidence", 0.5))
            return IntentResult(category=category, confidence=confidence)
        except Exception as exc:
            logger.warning("openai_intent_failed", error=str(exc))
            return fallback

    # ------------------------------------------------------------------
    # Entity extraction
    # ------------------------------------------------------------------

    def _extract_entities(self, text: str) -> dict:
        entities: dict = {}

        m = _PATTERNS["package_code"].search(text)
        if m:
            entities["package_code"] = m.group(1).upper()

        m = _PATTERNS["destination"].search(text)
        if m:
            entities["destination"] = m.group(1).lower()

        day_matches = _PATTERNS["day_number"].findall(text)
        if day_matches:
            entities["day_number"] = int(day_matches[0])

        m = _PATTERNS["price_type"].search(text)
        if m:
            entities["price_type"] = m.group(1).lower()

        return entities
