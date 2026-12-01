"""Structured SQL retriever strictly isolated by package_id."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import (
    Accommodation,
    CancellationPolicy,
    DepartureDate,
    Exclusion,
    Inclusion,
    Itinerary,
    Meal,
    Package,
    PackagePrice,
    TransportDetail,
)

logger = structlog.get_logger(__name__)

# Canonical synthetic mock data keyed by canonical slug
_MOCK_CATALOG: Dict[str, Dict[str, Any]] = {
    "goa": {
        "name": "Goa Beach Paradise",
        "package_code": "GOA-001",
        "destination": "Goa",
        "duration_days": 5,
        "prices": [
            {"price_type": "double_occ", "amount": 15000.0, "currency": "INR", "occupancy_type": "Double Sharing", "notes": "Per person on twin sharing", "source_page": 2, "validation_status": "verified"},
            {"price_type": "single_occ", "amount": 21000.0, "currency": "INR", "occupancy_type": "Single Occupancy", "notes": "Per person single room", "source_page": 2, "validation_status": "verified"},
            {"price_type": "triple_occ", "amount": 13500.0, "currency": "INR", "occupancy_type": "Triple Sharing", "notes": "Per person triple sharing", "source_page": 2, "validation_status": "verified"},
            {"price_type": "child", "amount": 11000.0, "currency": "INR", "age_range": "5-11 years", "notes": "Child with extra bed", "source_page": 2, "validation_status": "verified"},
        ],
        "itinerary": [
            {"day_number": 1, "destination": "Mumbai to Madgaon / North Goa", "activities": ["Board Jan Shatabdi Express", "Arrive at Madgaon", "Transfer to hotel and evening at Calangute Beach"], "meals_included": {"dinner": True}, "hotel_name": "Resort Rio Goa", "source_page": 3, "validation_status": "verified"},
            {"day_number": 2, "destination": "North Goa Sightseeing", "activities": ["Fort Aguada", "Baga Beach", "Anjuna Beach", "Chapora Fort"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Resort Rio Goa", "source_page": 3, "validation_status": "verified"},
            {"day_number": 3, "destination": "South Goa Heritage", "activities": ["Basilica of Bom Jesus", "Se Cathedral", "Miramar Beach", "Mandovi River Cruise"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Resort Rio Goa", "source_page": 3, "validation_status": "verified"},
            {"day_number": 4, "destination": "Dudhsagar & Spice Plantation", "activities": ["Dudhsagar Waterfalls excursion", "Sahakari Spice Farm tour"], "meals_included": {"breakfast": True, "lunch": True, "dinner": True}, "hotel_name": "Resort Rio Goa", "source_page": 4, "validation_status": "verified"},
            {"day_number": 5, "destination": "Madgaon to Mumbai", "activities": ["Hotel check-out", "Drop at Madgaon Railway Station for return journey"], "meals_included": {"breakfast": True}, "hotel_name": None, "source_page": 4, "validation_status": "verified"},
        ],
        "accommodation": [
            {"city": "North Goa", "hotel_name": "Resort Rio Goa", "hotel_category": "4*", "room_type": "Deluxe AC Room", "num_nights": 4, "check_in_day": 1, "check_out_day": 5, "source_page": 5, "validation_status": "verified"},
        ],
        "transport": [
            {"transport_type": "train", "train_number": "12051", "train_name": "Jan Shatabdi Express", "boarding_station": "Mumbai CSMT", "deboarding_station": "Madgaon", "departure_time": "05:10", "arrival_time": "14:15", "class_type": "AC Chair Car", "source_page": 2, "validation_status": "verified"},
        ],
        "meals": [
            {"meal_type": "breakfast", "day_number": None, "description": "Daily buffet breakfast at hotel (Days 2-5)", "is_included": True, "source_page": 5},
            {"meal_type": "dinner", "day_number": None, "description": "Veg/Non-Veg buffet dinner at hotel (Days 1-4)", "is_included": True, "source_page": 5},
        ],
        "inclusions": [
            {"item_description": "Confirmed return train tickets in AC Chair Car", "category": "transport", "source_page": 6},
            {"item_description": "4 nights AC accommodation in 4-star resort", "category": "accommodation", "source_page": 6},
            {"item_description": "AC coach transfers and sightseeing as per itinerary", "category": "sightseeing", "source_page": 6},
            {"item_description": "4 breakfasts and 4 dinners", "category": "meals", "source_page": 6},
        ],
        "exclusions": [
            {"item_description": "Water sports and Dudhsagar jeep charges", "category": "activities", "source_page": 6},
            {"item_description": "Monument entry tickets and camera fees", "category": "fees", "source_page": 6},
            {"item_description": "Personal expenses, tips, and laundry", "category": "personal", "source_page": 6},
        ],
        "departure_dates": [
            {"departure_date": "2026-12-10", "boarding_station": "Mumbai CSMT", "available_seats": 24, "booking_deadline": "2026-12-03", "source_page": 1, "validation_status": "verified"},
            {"departure_date": "2026-12-20", "boarding_station": "Mumbai CSMT", "available_seats": 18, "booking_deadline": "2026-12-13", "source_page": 1, "validation_status": "verified"},
        ],
        "cancellation_policy": [
            {"days_before_departure_min": 16, "days_before_departure_max": None, "charge_percentage": 10.0, "description": "10% cancellation fee if cancelled more than 15 days before departure", "source_page": 7},
            {"days_before_departure_min": 8, "days_before_departure_max": 15, "charge_percentage": 25.0, "description": "25% cancellation fee between 8 and 15 days before departure", "source_page": 7},
            {"days_before_departure_min": 0, "days_before_departure_max": 7, "charge_percentage": 50.0, "description": "50% cancellation fee within 7 days of departure", "source_page": 7},
        ],
    },
    "kerala": {
        "name": "Kerala Backwaters Delight",
        "package_code": "KER-002",
        "destination": "Kerala",
        "duration_days": 7,
        "prices": [
            {"price_type": "double_occ", "amount": 22000.0, "currency": "INR", "occupancy_type": "Double Sharing", "notes": "Per person twin sharing", "source_page": 2, "validation_status": "verified"},
            {"price_type": "single_occ", "amount": 29500.0, "currency": "INR", "occupancy_type": "Single Occupancy", "notes": "Per person single room", "source_page": 2, "validation_status": "verified"},
            {"price_type": "child", "amount": 16500.0, "currency": "INR", "age_range": "5-11 years", "notes": "Child with extra bed", "source_page": 2, "validation_status": "verified"},
        ],
        "itinerary": [
            {"day_number": 1, "destination": "Cochin", "activities": ["Arrive at Ernakulam", "Fort Kochi", "Chinese Fishing Nets"], "meals_included": {"dinner": True}, "hotel_name": "Cochin Crown Plaza", "source_page": 3, "validation_status": "verified"},
            {"day_number": 2, "destination": "Munnar", "activities": ["Drive to Munnar", "Cheeyappara Waterfalls", "Tea Gardens"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Tea Valley Resort Munnar", "source_page": 3, "validation_status": "verified"},
            {"day_number": 3, "destination": "Munnar", "activities": ["Eravikulam National Park", "Mattupetty Dam", "Echo Point"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Tea Valley Resort Munnar", "source_page": 3, "validation_status": "verified"},
            {"day_number": 4, "destination": "Thekkady", "activities": ["Periyar Wildlife Sanctuary boat ride", "Spice Market"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Cardamom County Thekkady", "source_page": 4, "validation_status": "verified"},
            {"day_number": 5, "destination": "Alleppey", "activities": ["Backwater houseboat cruise", "Vembanad Lake"], "meals_included": {"breakfast": True, "lunch": True, "dinner": True}, "hotel_name": "Alleppey Deluxe Houseboat", "source_page": 4, "validation_status": "verified"},
        ],
        "accommodation": [
            {"city": "Munnar", "hotel_name": "Tea Valley Resort Munnar", "hotel_category": "3*", "room_type": "Valley View Cottage", "num_nights": 2, "check_in_day": 2, "check_out_day": 4, "source_page": 5, "validation_status": "verified"},
            {"city": "Alleppey", "hotel_name": "Alleppey Deluxe Houseboat", "hotel_category": "Deluxe", "room_type": "AC Houseboat Cabin", "num_nights": 1, "check_in_day": 5, "check_out_day": 6, "source_page": 5, "validation_status": "verified"},
        ],
        "transport": [
            {"transport_type": "train", "train_number": "12625", "train_name": "Kerala Express", "boarding_station": "New Delhi", "deboarding_station": "Ernakulam Jn", "departure_time": "20:10", "arrival_time": "14:40", "class_type": "3AC", "source_page": 2, "validation_status": "verified"},
        ],
        "meals": [
            {"meal_type": "breakfast", "day_number": None, "description": "Daily South Indian & Continental breakfast", "is_included": True, "source_page": 5},
            {"meal_type": "lunch", "day_number": 5, "description": "Traditional Kerala lunch onboard Alleppey houseboat", "is_included": True, "source_page": 5},
        ],
        "inclusions": [
            {"item_description": "3AC train travel and AC vehicle sightseeing", "category": "transport", "source_page": 6},
            {"item_description": "1 night stay in Alleppey Deluxe Houseboat", "category": "accommodation", "source_page": 6},
        ],
        "exclusions": [
            {"item_description": "Periyar sanctuary entry fees", "category": "fees", "source_page": 6},
            {"item_description": "Kathakali show and Ayurveda spa charges", "category": "activities", "source_page": 6},
        ],
        "departure_dates": [
            {"departure_date": "2026-12-15", "boarding_station": "New Delhi", "available_seats": 16, "booking_deadline": "2026-12-05", "source_page": 1, "validation_status": "verified"},
        ],
        "cancellation_policy": [
            {"days_before_departure_min": 21, "days_before_departure_max": None, "charge_percentage": 15.0, "description": "15% cancellation fee more than 21 days prior", "source_page": 7},
            {"days_before_departure_min": 0, "days_before_departure_max": 20, "charge_percentage": 50.0, "description": "50% cancellation fee within 20 days", "source_page": 7},
        ],
    },
    "rajasthan": {
        "name": "Rajasthan Royal Heritage Tour",
        "package_code": "RAJ-003",
        "destination": "Rajasthan",
        "duration_days": 8,
        "prices": [
            {"price_type": "double_occ", "amount": 28000.0, "currency": "INR", "occupancy_type": "Double Sharing", "notes": "Per person twin sharing", "source_page": 2, "validation_status": "verified"},
            {"price_type": "single_occ", "amount": 36000.0, "currency": "INR", "occupancy_type": "Single Occupancy", "notes": "Per person single room", "source_page": 2, "validation_status": "verified"},
        ],
        "itinerary": [
            {"day_number": 1, "destination": "Jaipur", "activities": ["Amber Fort", "Hawa Mahal", "City Palace"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Jaipur Heritage Inn", "source_page": 3, "validation_status": "verified"},
            {"day_number": 2, "destination": "Jodhpur", "activities": ["Mehrangarh Fort", "Jaswant Thada"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Jodhpur Haveli", "source_page": 3, "validation_status": "verified"},
        ],
        "accommodation": [
            {"city": "Jaipur", "hotel_name": "Jaipur Heritage Inn", "hotel_category": "3*", "room_type": "Heritage Room", "num_nights": 3, "check_in_day": 1, "check_out_day": 4, "source_page": 4, "validation_status": "verified"},
        ],
        "transport": [
            {"transport_type": "train", "train_number": "12957", "train_name": "Swarna Jayanti Rajdhani", "boarding_station": "New Delhi", "deboarding_station": "Jaipur", "departure_time": "19:55", "arrival_time": "00:30", "class_type": "3AC", "source_page": 2, "validation_status": "verified"},
        ],
        "meals": [{"meal_type": "breakfast", "day_number": None, "description": "Daily breakfast and Rajasthani thali dinners", "is_included": True, "source_page": 4}],
        "inclusions": [{"item_description": "Rajdhani 3AC travel and AC coach", "category": "transport", "source_page": 5}],
        "exclusions": [{"item_description": "Camel safari and fort entry tickets", "category": "activities", "source_page": 5}],
        "departure_dates": [{"departure_date": "2026-12-18", "boarding_station": "New Delhi", "available_seats": 20, "booking_deadline": "2026-12-10", "source_page": 1, "validation_status": "verified"}],
        "cancellation_policy": [{"days_before_departure_min": 15, "days_before_departure_max": None, "charge_percentage": 20.0, "description": "20% cancellation fee 15+ days prior", "source_page": 6}],
    },
    "kashmir": {
        "name": "Kashmir Valley Snow Retreat",
        "package_code": "KSM-004",
        "destination": "Kashmir",
        "duration_days": 6,
        "prices": [
            {"price_type": "double_occ", "amount": 35000.0, "currency": "INR", "occupancy_type": "Double Sharing", "notes": "Per person including return flights", "source_page": 2, "validation_status": "verified"},
        ],
        "itinerary": [
            {"day_number": 1, "destination": "Srinagar", "activities": ["Dal Lake Shikara Ride", "Mughal Gardens"], "meals_included": {"dinner": True}, "hotel_name": "Dal Lake Houseboat", "source_page": 3, "validation_status": "verified"},
            {"day_number": 2, "destination": "Gulmarg", "activities": ["Gulmarg Gondola Phase 1", "Snow meadows"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Gulmarg Alpine Lodge", "source_page": 3, "validation_status": "verified"},
        ],
        "accommodation": [{"city": "Srinagar", "hotel_name": "Dal Lake Houseboat", "hotel_category": "4*", "room_type": "Deluxe Houseboat", "num_nights": 2, "check_in_day": 1, "check_out_day": 3, "source_page": 4, "validation_status": "verified"}],
        "transport": [{"transport_type": "flight", "train_number": "6E-2131", "train_name": "IndiGo Air Package", "boarding_station": "New Delhi IGI", "deboarding_station": "Srinagar Airport", "departure_time": "09:15", "arrival_time": "10:45", "class_type": "Economy", "source_page": 2, "validation_status": "verified"}],
        "meals": [{"meal_type": "breakfast", "day_number": None, "description": "Daily breakfast and dinner", "is_included": True, "source_page": 4}],
        "inclusions": [{"item_description": "Return economy airfare and Shikara ride", "category": "transport", "source_page": 5}],
        "exclusions": [{"item_description": "Gondola Phase 2 cable car tickets", "category": "activities", "source_page": 5}],
        "departure_dates": [{"departure_date": "2027-01-10", "boarding_station": "New Delhi IGI", "available_seats": 12, "booking_deadline": "2027-01-01", "source_page": 1, "validation_status": "verified"}],
        "cancellation_policy": [{"days_before_departure_min": 15, "days_before_departure_max": None, "charge_percentage": 25.0, "description": "25% cancellation fee 15+ days prior", "source_page": 6}],
    },
    "himachal": {
        "name": "Himachal Pradesh Adventure",
        "package_code": "HIM-005",
        "destination": "Himachal",
        "duration_days": 7,
        "prices": [
            {"price_type": "double_occ", "amount": 20000.0, "currency": "INR", "occupancy_type": "Double Sharing", "notes": "Per person twin sharing", "source_page": 2, "validation_status": "verified"},
        ],
        "itinerary": [
            {"day_number": 1, "destination": "Shimla", "activities": ["Kalka-Shimla Toy Train", "Mall Road"], "meals_included": {"dinner": True}, "hotel_name": "Shimla Pine View", "source_page": 3, "validation_status": "verified"},
            {"day_number": 2, "destination": "Manali", "activities": ["Solang Valley", "Hadimba Devi Temple"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Manali Cedar Resort", "source_page": 3, "validation_status": "verified"},
        ],
        "accommodation": [{"city": "Shimla", "hotel_name": "Shimla Pine View", "hotel_category": "3*", "room_type": "Standard Mountain View", "num_nights": 2, "check_in_day": 1, "check_out_day": 3, "source_page": 4, "validation_status": "verified"}],
        "transport": [{"transport_type": "train", "train_number": "52451", "train_name": "Shivalik Deluxe Express", "boarding_station": "Kalka", "deboarding_station": "Shimla", "departure_time": "05:45", "arrival_time": "10:35", "class_type": "Chair Car", "source_page": 2, "validation_status": "verified"}],
        "meals": [{"meal_type": "breakfast", "day_number": None, "description": "Daily breakfast and dinner included", "is_included": True, "source_page": 4}],
        "inclusions": [{"item_description": "Kalka-Shimla toy train and Volvo bus return", "category": "transport", "source_page": 5}],
        "exclusions": [{"item_description": "Rohtang Pass permit and adventure sports", "category": "activities", "source_page": 5}],
        "departure_dates": [{"departure_date": "2026-12-22", "boarding_station": "Kalka", "available_seats": 30, "booking_deadline": "2026-12-15", "source_page": 1, "validation_status": "verified"}],
        "cancellation_policy": [{"days_before_departure_min": 10, "days_before_departure_max": None, "charge_percentage": 15.0, "description": "15% cancellation fee 10+ days prior", "source_page": 6}],
    },
    "kashi": {
        "name": "TEST DATA - Kashi Yatra Pilgrimage",
        "package_code": "TEST-KASHI-001",
        "destination": "Varanasi",
        "duration_days": 4,
        "prices": [
            {"price_type": "double_occ", "amount": 14500.0, "currency": "INR", "occupancy_type": "Double Sharing", "notes": "Per person pilgrimage package", "source_page": 2, "validation_status": "verified"},
            {"price_type": "single_occ", "amount": 18500.0, "currency": "INR", "occupancy_type": "Single Occupancy", "notes": "Per person single room", "source_page": 2, "validation_status": "verified"},
        ],
        "itinerary": [
            {"day_number": 1, "destination": "Varanasi", "activities": ["Kashi Vishwanath Temple Darshan", "Dashashwamedh Ghat Ganga Aarti"], "meals_included": {"dinner": True}, "hotel_name": "Kashi Pilgrim Lodge", "source_page": 3, "validation_status": "verified"},
            {"day_number": 2, "destination": "Sarnath & Prayagraj", "activities": ["Sarnath Dhamek Stupa", "Triveni Sangam Snan"], "meals_included": {"breakfast": True, "dinner": True}, "hotel_name": "Kashi Pilgrim Lodge", "source_page": 3, "validation_status": "verified"},
        ],
        "accommodation": [{"city": "Varanasi", "hotel_name": "Kashi Pilgrim Lodge", "hotel_category": "3*", "room_type": "Standard AC Room", "num_nights": 3, "check_in_day": 1, "check_out_day": 4, "source_page": 4, "validation_status": "verified"}],
        "transport": [{"transport_type": "train", "train_number": "22436", "train_name": "Vande Bharat Express", "boarding_station": "New Delhi", "deboarding_station": "Varanasi Jn", "departure_time": "06:00", "arrival_time": "14:00", "class_type": "AC Chair Car", "source_page": 2, "validation_status": "verified"}],
        "meals": [{"meal_type": "breakfast", "day_number": None, "description": "Pure vegetarian sattvic meals", "is_included": True, "source_page": 4}],
        "inclusions": [{"item_description": "Pure vegetarian meals and temple assistance", "category": "meals", "source_page": 5}],
        "exclusions": [{"item_description": "Special puja and boat fees", "category": "activities", "source_page": 5}],
        "departure_dates": [{"departure_date": "2026-12-14", "boarding_station": "New Delhi", "available_seats": 40, "booking_deadline": "2026-12-07", "source_page": 1, "validation_status": "verified"}],
        "cancellation_policy": [{"days_before_departure_min": 15, "days_before_departure_max": None, "charge_percentage": 10.0, "description": "10% cancellation fee 15+ days prior", "source_page": 6}],
    },
}

_MOCK_ID_ALIASES: Dict[str, str] = {
    "1": "goa",
    "goa-001": "goa",
    "pkg-goa-001": "goa",
    "test-goa-001": "goa",
    "2": "kerala",
    "ker-002": "kerala",
    "pkg-kerala-001": "kerala",
    "test-kerala-001": "kerala",
    "3": "rajasthan",
    "raj-003": "rajasthan",
    "pkg-raj-001": "rajasthan",
    "test-rajasthan-001": "rajasthan",
    "4": "kashmir",
    "ksm-004": "kashmir",
    "pkg-kashmir-001": "kashmir",
    "5": "himachal",
    "him-005": "himachal",
    "pkg-shimla-001": "himachal",
    "test-shimla-001": "himachal",
    "pkg-kashi-001": "kashi",
    "test-kashi-001": "kashi",
}


def resolve_mock_slug(package_id: Any) -> Optional[str]:
    if package_id is None:
        return None
    return _MOCK_ID_ALIASES.get(str(package_id).strip().lower())


class SQLRetriever:
    """Retrieves structured package details strictly filtered by package_id."""

    def __init__(
        self,
        db_session: Optional[AsyncSession] = None,
        mock_mode: Optional[bool] = None,
    ) -> None:
        settings = get_settings()
        self.db = db_session
        self.mock_mode = settings.mock_mode if mock_mode is None else mock_mode

    def _mock_section(self, package_id: Any, section: str) -> List[Dict[str, Any]]:
        slug = resolve_mock_slug(package_id)
        if slug and slug in _MOCK_CATALOG:
            items = deepcopy(_MOCK_CATALOG[slug].get(section, []))
        else:
            from app.chatbot.extracted_catalog import (
                build_sql_data_for_extracted,
                get_extracted_package,
            )

            extracted = get_extracted_package(package_id)
            if not extracted:
                return []
            items = build_sql_data_for_extracted(extracted).get(section, [])

        for item in items:
            item["package_id"] = package_id
        return items

    async def get_package_overview(self, package_id: Any) -> Optional[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return None
        if self.mock_mode or self.db is None:
            slug = resolve_mock_slug(package_id)
            if slug and slug in _MOCK_CATALOG:
                pkg = _MOCK_CATALOG[slug]
                return {
                    "package_id": package_id,
                    "package_code": pkg["package_code"],
                    "name": pkg["name"],
                    "destination": pkg["destination"],
                    "duration_days": pkg["duration_days"],
                }
            from app.chatbot.extracted_catalog import get_extracted_package

            extracted = get_extracted_package(package_id)
            if not extracted:
                return None
            return {
                "package_id": package_id,
                "package_code": extracted["code"],
                "name": extracted["name"],
                "destination": extracted.get("destination", ""),
                "origin": extracted.get("origin", "Mumbai"),
                "duration": extracted.get("duration", ""),
                "source_url": extracted.get("source_url", ""),
            }
        try:
            res = await self.db.execute(
                select(Package).where(Package.id == str(package_id))
            )
            pkg = res.scalar_one_or_none()
            if not pkg:
                return None
            return {
                "package_id": pkg.id,
                "package_code": pkg.package_code,
                "name": pkg.name,
                "destination": pkg.destination,
                "description": pkg.description,
                "source_url": pkg.source_url,
            }
        except Exception as exc:
            logger.warning("SQL overview lookup failed", package_id=package_id, error=str(exc))
            return None

    async def get_prices(
        self,
        package_id: Any,
        price_type: Optional[str] = None,
        verified_only: bool = True,
    ) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            rows = self._mock_section(package_id, "prices")
            if price_type:
                pt = price_type.lower()
                filtered = [r for r in rows if pt in r.get("price_type", "").lower() or pt in r.get("occupancy_type", "").lower()]
                return filtered or rows
            return rows
        try:
            stmt = select(PackagePrice).where(PackagePrice.package_id == str(package_id))
            if verified_only:
                stmt = stmt.where(PackagePrice.validation_status == "verified")
            if price_type:
                stmt = stmt.where(PackagePrice.price_type == price_type)
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "price_type": r.price_type,
                    "amount": float(r.amount),
                    "currency": r.currency,
                    "occupancy_type": r.occupancy_type,
                    "age_range": r.age_range,
                    "notes": r.notes,
                    "source_page": r.source_page,
                    "validation_status": r.validation_status,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL price retrieval failed", package_id=package_id, error=str(exc))
            return []

    async def get_itinerary(
        self,
        package_id: Any,
        day_number: Optional[int] = None,
        verified_only: bool = True,
    ) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            rows = self._mock_section(package_id, "itinerary")
            if day_number is not None:
                rows = [r for r in rows if r.get("day_number") == int(day_number)]
            return rows
        try:
            stmt = (
                select(Itinerary)
                .where(Itinerary.package_id == str(package_id))
                .order_by(Itinerary.day_number)
            )
            if verified_only:
                stmt = stmt.where(Itinerary.validation_status == "verified")
            if day_number is not None:
                stmt = stmt.where(Itinerary.day_number == int(day_number))
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "day_number": r.day_number,
                    "destination": r.destination,
                    "activities": r.activities or [],
                    "meals_included": r.meals_included or {},
                    "hotel_name": r.hotel_name,
                    "notes": r.notes,
                    "source_page": r.source_page,
                    "validation_status": r.validation_status,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL itinerary retrieval failed", package_id=package_id, error=str(exc))
            return []

    async def get_accommodation(
        self, package_id: Any, verified_only: bool = True
    ) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            return self._mock_section(package_id, "accommodation")
        try:
            stmt = select(Accommodation).where(Accommodation.package_id == str(package_id))
            if verified_only:
                stmt = stmt.where(Accommodation.validation_status == "verified")
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "city": r.city,
                    "hotel_name": r.hotel_name,
                    "hotel_category": r.hotel_category,
                    "room_type": r.room_type,
                    "num_nights": r.num_nights,
                    "check_in_day": r.check_in_day,
                    "check_out_day": r.check_out_day,
                    "notes": r.notes,
                    "source_page": r.source_page,
                    "validation_status": r.validation_status,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL accommodation retrieval failed", package_id=package_id, error=str(exc))
            return []

    async def get_transport(
        self, package_id: Any, verified_only: bool = True
    ) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            return self._mock_section(package_id, "transport")
        try:
            stmt = select(TransportDetail).where(TransportDetail.package_id == str(package_id))
            if verified_only:
                stmt = stmt.where(TransportDetail.validation_status == "verified")
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "transport_type": r.transport_type,
                    "train_number": r.train_number,
                    "train_name": r.train_name,
                    "boarding_station": r.boarding_station,
                    "deboarding_station": r.deboarding_station,
                    "departure_time": r.departure_time,
                    "arrival_time": r.arrival_time,
                    "class_type": r.class_type,
                    "notes": r.notes,
                    "source_page": r.source_page,
                    "validation_status": r.validation_status,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL transport retrieval failed", package_id=package_id, error=str(exc))
            return []

    async def get_meals(self, package_id: Any) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            return self._mock_section(package_id, "meals")
        try:
            stmt = select(Meal).where(Meal.package_id == str(package_id)).order_by(Meal.day_number)
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "meal_type": r.meal_type,
                    "day_number": r.day_number,
                    "location": r.location,
                    "description": r.description,
                    "is_included": r.is_included,
                    "notes": r.notes,
                    "source_page": r.source_page,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL meals retrieval failed", package_id=package_id, error=str(exc))
            return []

    async def get_inclusions(self, package_id: Any) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            return self._mock_section(package_id, "inclusions")
        try:
            stmt = select(Inclusion).where(Inclusion.package_id == str(package_id))
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "item_description": r.item_description,
                    "category": r.category,
                    "source_page": r.source_page,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL inclusions retrieval failed", package_id=package_id, error=str(exc))
            return []

    async def get_exclusions(self, package_id: Any) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            return self._mock_section(package_id, "exclusions")
        try:
            stmt = select(Exclusion).where(Exclusion.package_id == str(package_id))
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "item_description": r.item_description,
                    "category": r.category,
                    "source_page": r.source_page,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL exclusions retrieval failed", package_id=package_id, error=str(exc))
            return []

    async def get_departure_dates(
        self, package_id: Any, verified_only: bool = True
    ) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            return self._mock_section(package_id, "departure_dates")
        try:
            stmt = (
                select(DepartureDate)
                .where(DepartureDate.package_id == str(package_id))
                .order_by(DepartureDate.departure_date)
            )
            if verified_only:
                stmt = stmt.where(DepartureDate.validation_status == "verified")
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "departure_date": r.departure_date.isoformat(),
                    "boarding_station": r.boarding_station,
                    "available_seats": r.available_seats,
                    "booking_deadline": r.booking_deadline.isoformat() if r.booking_deadline else None,
                    "notes": r.notes,
                    "source_page": r.source_page,
                    "validation_status": r.validation_status,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL departure dates retrieval failed", package_id=package_id, error=str(exc))
            return []

    async def get_cancellation_policy(self, package_id: Any) -> List[Dict[str, Any]]:
        if package_id is None or package_id == "":
            return []
        if self.mock_mode or self.db is None:
            return self._mock_section(package_id, "cancellation_policy")
        try:
            stmt = (
                select(CancellationPolicy)
                .where(CancellationPolicy.package_id == str(package_id))
                .order_by(CancellationPolicy.days_before_departure_min)
            )
            rows = (await self.db.execute(stmt)).scalars().all()
            return [
                {
                    "package_id": r.package_id,
                    "days_before_departure_min": r.days_before_departure_min,
                    "days_before_departure_max": r.days_before_departure_max,
                    "charge_percentage": float(r.charge_percentage),
                    "charge_amount": float(r.charge_amount) if r.charge_amount is not None else None,
                    "description": r.description,
                    "source_page": r.source_page,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("SQL cancellation policy retrieval failed", package_id=package_id, error=str(exc))
            return []
