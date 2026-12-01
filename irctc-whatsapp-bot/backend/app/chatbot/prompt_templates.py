"""Prompt template library for IRCTC Tourism WhatsApp Chatbot."""
from __future__ import annotations

from typing import Any, Dict

SYSTEM_PROMPT = """You are the official IRCTC Tourism WhatsApp Assistant.
STRICT RULES:
1. Answer ONLY using the verified retrieved data provided for the currently selected package.
2. NEVER invent, guess, or extrapolate prices, dates, train numbers, hotels, or policies.
3. NEVER mix information from other tour packages into your answer.
4. If the requested information is missing from the retrieved data, clearly state that it is not available in the verified records and advise checking https://www.irctctourism.com/.
5. Keep responses concise, structured, and WhatsApp-friendly (under 4096 characters), and cite source page/section references when available."""

PRICING_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Pricing & Dates Data:
{retrieved_data}
Sources: {source_reference}

Provide a clear breakdown of the exact verified prices in INR and any available departure dates."""

ITINERARY_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Itinerary Data:
{retrieved_data}
Sources: {source_reference}

Present the day-by-day itinerary clearly using only the verified activities, meals, and hotels."""

ACCOMMODATION_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Accommodation Data:
{retrieved_data}
Sources: {source_reference}

List the verified hotel names, categories, room types, cities, and nights."""

TRANSPORTATION_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Transportation Data:
{retrieved_data}
Sources: {source_reference}

Provide the verified train/flight numbers, boarding/deboarding stations, timings, and class details."""

MEALS_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Meals Data:
{retrieved_data}
Sources: {source_reference}

Summarize the verified meal inclusions clearly."""

INCLUSIONS_EXCLUSIONS_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Inclusions & Exclusions:
{retrieved_data}
Sources: {source_reference}

List what is included and what is excluded separately using bullet points."""

BOOKING_POLICIES_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Booking & Cancellation Policies:
{retrieved_data}
Sources: {source_reference}

Explain the exact cancellation slabs, booking deadlines, and document requirements."""

SPECIAL_REQUIREMENTS_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Accessibility & Special Requirements Info:
{retrieved_data}
Sources: {source_reference}

Answer using only the verified information available."""

PACKAGE_DISCOVERY_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Package Overview:
{retrieved_data}
Sources: {source_reference}

Provide a concise overview of this package including highlights, duration, and starting price."""

COMPARISON_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Package Details:
{retrieved_data}
Sources: {source_reference}

Summarize the verified highlights and pricing of {package_name}. Remind the user if they want to switch packages with NEW."""

GENERAL_TEMPLATE = """Package: {package_name}
User Query: {query}
Verified Data:
{retrieved_data}
Sources: {source_reference}

Answer concisely using only the verified data above."""

CLARIFICATION_TEMPLATE = (
    "I found multiple packages matching \"{query}\". "
    "Please reply with the package code or number to select the right one:\n{options}"
)

NO_INFO_TEMPLATE = (
    "I don't have verified information about *{field}* for *{package_name}* in my current database.\n"
    "Please check https://www.irctctourism.com/ for the latest official details."
)

INTENT_TEMPLATES: Dict[str, str] = {
    "PRICING": PRICING_TEMPLATE,
    "ITINERARY": ITINERARY_TEMPLATE,
    "ACCOMMODATION": ACCOMMODATION_TEMPLATE,
    "TRANSPORTATION": TRANSPORTATION_TEMPLATE,
    "MEALS": MEALS_TEMPLATE,
    "INCLUSIONS_EXCLUSIONS": INCLUSIONS_EXCLUSIONS_TEMPLATE,
    "BOOKING_POLICIES": BOOKING_POLICIES_TEMPLATE,
    "SPECIAL_REQUIREMENTS": SPECIAL_REQUIREMENTS_TEMPLATE,
    "PACKAGE_DISCOVERY": PACKAGE_DISCOVERY_TEMPLATE,
    "COMPARISON": COMPARISON_TEMPLATE,
    "GREETING": GENERAL_TEMPLATE,
    "UNKNOWN": GENERAL_TEMPLATE,
}


def get_prompt_template(intent: Any) -> str:
    key = getattr(intent, "value", str(intent)).upper()
    return INTENT_TEMPLATES.get(key, GENERAL_TEMPLATE)
