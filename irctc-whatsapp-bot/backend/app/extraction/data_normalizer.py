"""Data Normalizer — converts raw extracted text & tables to structured Pydantic models."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.extraction.document_parser import ParsedDocument
from app.extraction.table_extractor import ExtractedTable


# ---------------------------------------------------------------------------
# Normalized Pydantic Models (with full source provenance)
# ---------------------------------------------------------------------------

class ProvenanceMixin(BaseModel):
    source_page: Optional[int] = None
    source_table: Optional[int] = None
    row_number: Optional[int] = None
    col_number: Optional[int] = None


class PackageOverview(ProvenanceMixin):
    package_code: Optional[str] = None
    name: Optional[str] = None
    destination: Optional[str] = None
    duration: Optional[str] = None
    description: Optional[str] = None


class PricingData(ProvenanceMixin):
    price_type: str
    amount: Decimal
    currency: str = "INR"
    occupancy_type: Optional[str] = None
    age_range: Optional[str] = None
    notes: Optional[str] = None


class ItineraryData(ProvenanceMixin):
    day_number: int
    destination: Optional[str] = None
    activities: List[str] = Field(default_factory=list)
    meals_included: Dict[str, Any] = Field(default_factory=dict)
    hotel_name: Optional[str] = None
    notes: Optional[str] = None


class AccommodationData(ProvenanceMixin):
    city: Optional[str] = None
    hotel_name: Optional[str] = None
    hotel_category: Optional[str] = None
    room_type: Optional[str] = None
    num_nights: Optional[int] = None
    check_in_day: Optional[int] = None
    check_out_day: Optional[int] = None
    notes: Optional[str] = None


class TransportData(ProvenanceMixin):
    transport_type: str = "train"
    train_number: Optional[str] = None
    train_name: Optional[str] = None
    boarding_station: Optional[str] = None
    deboarding_station: Optional[str] = None
    departure_time: Optional[str] = None
    arrival_time: Optional[str] = None
    class_type: Optional[str] = None
    notes: Optional[str] = None


class MealData(ProvenanceMixin):
    meal_type: str
    day_number: Optional[int] = None
    location: Optional[str] = None
    description: Optional[str] = None
    is_included: bool = True
    notes: Optional[str] = None


class InclusionExclusionData(ProvenanceMixin):
    item_type: str  # "inclusion" | "exclusion"
    item_description: str
    category: Optional[str] = None


class DepartureDateData(ProvenanceMixin):
    departure_date: date
    boarding_station: Optional[str] = None
    available_seats: Optional[int] = None
    booking_deadline: Optional[date] = None
    notes: Optional[str] = None


class CancellationPolicyData(ProvenanceMixin):
    days_before_departure_min: int
    days_before_departure_max: Optional[int] = None
    charge_percentage: Decimal
    charge_amount: Optional[Decimal] = None
    description: Optional[str] = None


class NormalizedPackageDocument(BaseModel):
    overview: Optional[PackageOverview] = None
    prices: List[PricingData] = Field(default_factory=list)
    itinerary: List[ItineraryData] = Field(default_factory=list)
    accommodations: List[AccommodationData] = Field(default_factory=list)
    transports: List[TransportData] = Field(default_factory=list)
    meals: List[MealData] = Field(default_factory=list)
    inclusions_exclusions: List[InclusionExclusionData] = Field(default_factory=list)
    departure_dates: List[DepartureDateData] = Field(default_factory=list)
    cancellation_policies: List[CancellationPolicyData] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# DataNormalizer
# ---------------------------------------------------------------------------

class DataNormalizer:
    """Converts raw extracted PDF tables and text into validated Pydantic models."""

    _LAKH_RE = re.compile(r"([\d,.]+)\s*(lakh|lakhs|lac|lacs)\b", re.IGNORECASE)
    _CRORE_RE = re.compile(r"([\d,.]+)\s*(crore|crores|cr)\b", re.IGNORECASE)
    _DAY_RE = re.compile(r"(?:day\s*)?(\d+)", re.IGNORECASE)

    @classmethod
    def parse_indian_number(cls, value: Any) -> Optional[Decimal]:
        """Parse Indian formatted amounts like '₹ 1,25,000/-', '15,000.00', '1.5 lakh'."""
        if value is None:
            return None
        if isinstance(value, (int, float, Decimal)):
            try:
                return Decimal(str(value)).quantize(Decimal("0.01"))
            except InvalidOperation:
                return None

        text = str(value).strip()
        if not text:
            return None

        m_lakh = cls._LAKH_RE.search(text)
        if m_lakh:
            num = Decimal(m_lakh.group(1).replace(",", ""))
            return (num * Decimal("100000")).quantize(Decimal("0.01"))

        m_crore = cls._CRORE_RE.search(text)
        if m_crore:
            num = Decimal(m_crore.group(1).replace(",", ""))
            return (num * Decimal("10000000")).quantize(Decimal("0.01"))

        cleaned = re.sub(r"(?:rs\.?|inr|₹|/-|,|\s)", "", text, flags=re.IGNORECASE)
        match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
        if not match:
            return None
        try:
            return Decimal(match.group(0)).quantize(Decimal("0.01"))
        except InvalidOperation:
            return None

    @staticmethod
    def parse_date(value: Any) -> Optional[date]:
        """Parse common Indian & ISO date formats into a :class:`datetime.date`."""
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        if isinstance(value, datetime):
            return value.date()
        text = str(value or "").strip()
        if not text:
            return None

        for fmt in (
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%d %b %Y",
            "%d %B %Y",
            "%d-%b-%Y",
            "%d.%m.%Y",
        ):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return None

    @staticmethod
    def _infer_price_type(label: str) -> tuple[str, Optional[str]]:
        low = label.lower()
        if "single" in low:
            return "single_occ", "single"
        if "double" in low or "twin" in low:
            return "double_occ", "double"
        if "triple" in low:
            return "triple_occ", "triple"
        if "child" in low or "kid" in low:
            return "child", None
        if "gst" in low or "tax" in low:
            return "gst", None
        if "total" in low:
            return "total", None
        return "adult_per_person", "double" if "adult" in low else None

    @staticmethod
    def _find_col(headers: List[str], keywords: tuple[str, ...]) -> Optional[int]:
        for idx, h in enumerate(headers):
            low = h.lower()
            if any(kw in low for kw in keywords):
                return idx
        return None

    def normalize_pricing_table(
        self, table: ExtractedTable, table_index: int = 0
    ) -> List[PricingData]:
        headers = table.headers
        label_col = self._find_col(headers, ("category", "type", "occupancy", "class", "sharing", "particular"))
        if label_col is None:
            label_col = 0
        price_col = self._find_col(headers, ("price", "amount", "fare", "cost", "rate", "tariff", "inr"))
        if price_col is None:
            price_col = 1 if len(headers) > 1 else 0
        notes_col = self._find_col(headers, ("note", "remark", "age", "detail"))

        results: List[PricingData] = []
        for r_idx, row in enumerate(table.rows, start=1):
            if len(row) <= price_col:
                continue
            label = row[label_col] if label_col < len(row) else ""
            amount = self.parse_indian_number(row[price_col])
            if amount is None:
                continue
            price_type, occ = self._infer_price_type(label)
            notes = row[notes_col] if notes_col is not None and notes_col < len(row) else None
            age_range = notes if price_type == "child" and notes else None
            results.append(
                PricingData(
                    price_type=price_type,
                    amount=amount,
                    currency="INR",
                    occupancy_type=occ,
                    age_range=age_range,
                    notes=notes or label or None,
                    source_page=table.page_number,
                    source_table=table_index,
                    row_number=r_idx,
                    col_number=price_col + 1,
                )
            )
        return results

    def normalize_itinerary_table(
        self, table: ExtractedTable, table_index: int = 0
    ) -> List[ItineraryData]:
        headers = table.headers
        day_col = self._find_col(headers, ("day",))
        if day_col is None:
            day_col = 0
        dest_col = self._find_col(headers, ("destination", "city", "place", "location", "sector"))
        act_col = self._find_col(headers, ("activit", "itinerary", "program", "schedule", "detail", "sightseeing"))
        hotel_col = self._find_col(headers, ("hotel", "stay", "accommodation", "night"))
        meal_col = self._find_col(headers, ("meal", "food", "breakfast", "dinner"))

        results: List[ItineraryData] = []
        for r_idx, row in enumerate(table.rows, start=1):
            if day_col >= len(row):
                continue
            m = self._DAY_RE.search(row[day_col])
            if not m:
                continue
            day_num = int(m.group(1))
            dest = row[dest_col].strip() if dest_col is not None and dest_col < len(row) else None
            raw_act = row[act_col] if act_col is not None and act_col < len(row) else ""
            activities = [
                a.strip() for a in re.split(r"[;\n•]+|,\s+", raw_act) if a.strip()
            ]
            hotel = row[hotel_col].strip() if hotel_col is not None and hotel_col < len(row) else None
            meals_str = row[meal_col].lower() if meal_col is not None and meal_col < len(row) else ""
            meals_included = {
                "breakfast": "breakfast" in meals_str or "b" == meals_str.strip(),
                "lunch": "lunch" in meals_str,
                "dinner": "dinner" in meals_str,
            } if meals_str else {}

            results.append(
                ItineraryData(
                    day_number=day_num,
                    destination=dest or None,
                    activities=activities,
                    meals_included=meals_included,
                    hotel_name=hotel or None,
                    source_page=table.page_number,
                    source_table=table_index,
                    row_number=r_idx,
                    col_number=day_col + 1,
                )
            )
        return results

    def normalize_accommodation_table(
        self, table: ExtractedTable, table_index: int = 0
    ) -> List[AccommodationData]:
        headers = table.headers
        city_col = self._find_col(headers, ("city", "destination", "place"))
        hotel_col = self._find_col(headers, ("hotel", "resort", "property"))
        cat_col = self._find_col(headers, ("category", "star", "rating"))
        nights_col = self._find_col(headers, ("night",))

        results: List[AccommodationData] = []
        for r_idx, row in enumerate(table.rows, start=1):
            hotel = row[hotel_col].strip() if hotel_col is not None and hotel_col < len(row) else None
            city = row[city_col].strip() if city_col is not None and city_col < len(row) else None
            if not (hotel or city):
                continue
            nights = None
            if nights_col is not None and nights_col < len(row):
                nm = re.search(r"\d+", row[nights_col])
                if nm:
                    nights = int(nm.group(0))
            results.append(
                AccommodationData(
                    city=city,
                    hotel_name=hotel,
                    hotel_category=row[cat_col].strip() if cat_col is not None and cat_col < len(row) else None,
                    num_nights=nights,
                    source_page=table.page_number,
                    source_table=table_index,
                    row_number=r_idx,
                )
            )
        return results

    def normalize_transport_table(
        self, table: ExtractedTable, table_index: int = 0
    ) -> List[TransportData]:
        headers = table.headers
        type_col = self._find_col(headers, ("mode", "type", "transport"))
        num_col = self._find_col(headers, ("train no", "number", "flight no"))
        name_col = self._find_col(headers, ("train name", "name", "carrier"))
        from_col = self._find_col(headers, ("from", "boarding", "origin", "depart"))
        to_col = self._find_col(headers, ("to", "deboarding", "destination", "arriv"))
        class_col = self._find_col(headers, ("class",))

        results: List[TransportData] = []
        for r_idx, row in enumerate(table.rows, start=1):
            t_type = (
                row[type_col].strip().lower()
                if type_col is not None and type_col < len(row) and row[type_col].strip()
                else "train"
            )
            if t_type not in ("train", "flight", "bus", "cab"):
                t_type = "flight" if "flight" in t_type else ("bus" if "bus" in t_type else "train")
            results.append(
                TransportData(
                    transport_type=t_type,
                    train_number=row[num_col].strip() if num_col is not None and num_col < len(row) else None,
                    train_name=row[name_col].strip() if name_col is not None and name_col < len(row) else None,
                    boarding_station=row[from_col].strip() if from_col is not None and from_col < len(row) else None,
                    deboarding_station=row[to_col].strip() if to_col is not None and to_col < len(row) else None,
                    class_type=row[class_col].strip() if class_col is not None and class_col < len(row) else None,
                    source_page=table.page_number,
                    source_table=table_index,
                    row_number=r_idx,
                )
            )
        return results

    def normalize_meal_table(
        self, table: ExtractedTable, table_index: int = 0
    ) -> List[MealData]:
        headers = table.headers
        type_col = self._find_col(headers, ("meal", "type"))
        day_col = self._find_col(headers, ("day",))
        desc_col = self._find_col(headers, ("detail", "description", "menu", "item"))

        results: List[MealData] = []
        for r_idx, row in enumerate(table.rows, start=1):
            raw_type = row[type_col].strip().lower() if type_col is not None and type_col < len(row) else "all"
            if raw_type not in ("breakfast", "lunch", "dinner", "all"):
                raw_type = "all"
            day_num = None
            if day_col is not None and day_col < len(row):
                dm = self._DAY_RE.search(row[day_col])
                if dm:
                    day_num = int(dm.group(1))
            desc = row[desc_col].strip() if desc_col is not None and desc_col < len(row) else " ".join(row)
            results.append(
                MealData(
                    meal_type=raw_type,
                    day_number=day_num,
                    description=desc,
                    source_page=table.page_number,
                    source_table=table_index,
                    row_number=r_idx,
                )
            )
        return results

    def normalize_inclusions_exclusions(
        self, table: ExtractedTable, table_index: int = 0
    ) -> List[InclusionExclusionData]:
        results: List[InclusionExclusionData] = []
        inc_col = self._find_col(table.headers, ("inclusion", "included"))
        exc_col = self._find_col(table.headers, ("exclusion", "excluded"))

        for r_idx, row in enumerate(table.rows, start=1):
            if inc_col is not None and inc_col < len(row) and row[inc_col].strip():
                results.append(
                    InclusionExclusionData(
                        item_type="inclusion",
                        item_description=row[inc_col].strip(),
                        source_page=table.page_number,
                        source_table=table_index,
                        row_number=r_idx,
                        col_number=inc_col + 1,
                    )
                )
            if exc_col is not None and exc_col < len(row) and row[exc_col].strip():
                results.append(
                    InclusionExclusionData(
                        item_type="exclusion",
                        item_description=row[exc_col].strip(),
                        source_page=table.page_number,
                        source_table=table_index,
                        row_number=r_idx,
                        col_number=exc_col + 1,
                    )
                )
        return results

    def normalize_departure_dates(
        self, table: ExtractedTable, table_index: int = 0
    ) -> List[DepartureDateData]:
        headers = table.headers
        date_col = self._find_col(headers, ("date", "departure")) or 0
        station_col = self._find_col(headers, ("station", "boarding", "origin"))
        seats_col = self._find_col(headers, ("seat", "avail"))

        results: List[DepartureDateData] = []
        for r_idx, row in enumerate(table.rows, start=1):
            if date_col >= len(row):
                continue
            parsed_date = self.parse_date(row[date_col])
            if not parsed_date:
                continue
            seats = None
            if seats_col is not None and seats_col < len(row):
                sm = re.search(r"\d+", row[seats_col])
                if sm:
                    seats = int(sm.group(0))
            results.append(
                DepartureDateData(
                    departure_date=parsed_date,
                    boarding_station=row[station_col].strip() if station_col is not None and station_col < len(row) else None,
                    available_seats=seats,
                    source_page=table.page_number,
                    source_table=table_index,
                    row_number=r_idx,
                    col_number=date_col + 1,
                )
            )
        return results

    def normalize_cancellation_policy(
        self, table: ExtractedTable, table_index: int = 0
    ) -> List[CancellationPolicyData]:
        headers = table.headers
        days_col = self._find_col(headers, ("day", "period", "before", "notice")) or 0
        pct_col = self._find_col(headers, ("charge", "deduction", "percent", "%", "refund"))
        if pct_col is None:
            pct_col = 1 if len(headers) > 1 else 0

        results: List[CancellationPolicyData] = []
        for r_idx, row in enumerate(table.rows, start=1):
            if max(days_col, pct_col) >= len(row):
                continue
            nums = [int(n) for n in re.findall(r"\d+", row[days_col])]
            if not nums:
                continue
            d_min = min(nums)
            d_max = max(nums) if len(nums) > 1 else None
            pct = self.parse_indian_number(row[pct_col])
            if pct is None:
                continue
            results.append(
                CancellationPolicyData(
                    days_before_departure_min=d_min,
                    days_before_departure_max=d_max,
                    charge_percentage=pct,
                    description=f"{row[days_col]}: {row[pct_col]}",
                    source_page=table.page_number,
                    source_table=table_index,
                    row_number=r_idx,
                    col_number=pct_col + 1,
                )
            )
        return results

    @staticmethod
    def classify_table_kind(headers: List[str]) -> str:
        joined = " ".join(h.lower() for h in headers)
        if any(k in joined for k in ("price", "tariff", "fare", "cost", "rate", "occupancy")):
            return "pricing"
        if "day" in joined and any(k in joined for k in ("destination", "activit", "itinerary", "program", "sightseeing")):
            return "itinerary"
        if any(k in joined for k in ("hotel", "accommodation", "resort")):
            return "accommodation"
        if any(k in joined for k in ("train", "flight", "boarding", "transport")):
            return "transport"
        if any(k in joined for k in ("inclusion", "exclusion")):
            return "inclusions_exclusions"
        if any(k in joined for k in ("departure", "schedule date")):
            return "departure_dates"
        if any(k in joined for k in ("cancel", "refund", "deduction")):
            return "cancellation"
        if any(k in joined for k in ("meal", "breakfast", "dinner")):
            return "meals"
        return "generic"

    def normalize_document(self, parsed_doc: ParsedDocument) -> NormalizedPackageDocument:
        """Normalize all tables and overview metadata from a :class:`ParsedDocument`."""
        normalized = NormalizedPackageDocument(
            overview=PackageOverview(
                description=parsed_doc.full_text[:1000] if parsed_doc.full_text else None,
                source_page=1 if parsed_doc.total_pages >= 1 else None,
            )
        )

        for idx, table in enumerate(parsed_doc.all_tables):
            kind = self.classify_table_kind(table.headers)
            if kind == "pricing":
                normalized.prices.extend(self.normalize_pricing_table(table, table_index=idx))
            elif kind == "itinerary":
                normalized.itinerary.extend(self.normalize_itinerary_table(table, table_index=idx))
            elif kind == "accommodation":
                normalized.accommodations.extend(self.normalize_accommodation_table(table, table_index=idx))
            elif kind == "transport":
                normalized.transports.extend(self.normalize_transport_table(table, table_index=idx))
            elif kind == "inclusions_exclusions":
                normalized.inclusions_exclusions.extend(self.normalize_inclusions_exclusions(table, table_index=idx))
            elif kind == "departure_dates":
                normalized.departure_dates.extend(self.normalize_departure_dates(table, table_index=idx))
            elif kind == "cancellation":
                normalized.cancellation_policies.extend(self.normalize_cancellation_policy(table, table_index=idx))
            elif kind == "meals":
                normalized.meals.extend(self.normalize_meal_table(table, table_index=idx))

        return normalized
