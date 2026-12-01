"""Table Validator — schema-aware validation for extracted PDF tables and normalized rows."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, List, Optional

from app.extraction.data_normalizer import DataNormalizer, ItineraryData, PricingData
from app.extraction.table_extractor import ExtractedTable


@dataclass
class ValidationIssue:
    """Individual issue detected during table validation."""

    severity: str  # "error" | "warning"
    code: str
    message: str
    row_number: Optional[int] = None
    column: Optional[str] = None


@dataclass
class ValidationResult:
    """Aggregated validation outcome for a table or dataset."""

    is_valid: bool
    overall_status: str  # "verified" | "warning" | "failed"
    issues: List[ValidationIssue] = field(default_factory=list)
    table_type: str = "generic"


TableValidationResult = ValidationResult


class TableValidator:
    """Validates extracted tables against domain schemas & consistency rules."""

    REQUIRED_COLUMNS = {
        "pricing": [("category", "type", "occupancy", "class", "sharing", "particular"), ("price", "amount", "fare", "cost", "rate", "tariff")],
        "itinerary": [("day",), ("destination", "city", "place", "activit", "itinerary", "program")],
        "departure_dates": [("date", "departure")],
        "cancellation": [("day", "period", "before", "notice"), ("charge", "deduction", "percent", "%")],
    }

    def validate_table(
        self, table: ExtractedTable | dict[str, Any], table_type: Optional[str] = None
    ) -> ValidationResult:
        """Validate raw extracted table headers, rows, duplicates, and domain values."""
        if isinstance(table, dict):
            headers = list(table.get("headers", []))
            rows = list(table.get("rows", []))
            page_no = int(table.get("page_number", 1))
            tbl = ExtractedTable(
                headers=headers,
                rows=rows,
                bounding_box=table.get("bounding_box", {}),
                page_number=page_no,
            )
        else:
            tbl = table
            headers = tbl.headers
            rows = tbl.rows

        inferred_type = table_type or DataNormalizer.classify_table_kind(headers)
        issues: List[ValidationIssue] = []

        if not headers:
            issues.append(
                ValidationIssue("error", "MISSING_HEADERS", "Table has no header columns")
            )
            return ValidationResult(False, "failed", issues, inferred_type)

        if not rows:
            issues.append(
                ValidationIssue("error", "EMPTY_ROWS", "Table contains no data rows")
            )
            return ValidationResult(False, "failed", issues, inferred_type)

        # Check required schema columns
        for req_group in self.REQUIRED_COLUMNS.get(inferred_type, []):
            if not any(
                any(kw in h.lower() for kw in req_group)
                for h in headers
            ):
                issues.append(
                    ValidationIssue(
                        "error",
                        "MISSING_REQUIRED_COLUMN",
                        f"Missing required column matching one of {req_group}",
                    )
                )

        # Duplicate row detection & merged/empty cell checks
        seen_rows: set[tuple[str, ...]] = set()
        for idx, row in enumerate(rows, start=1):
            norm = tuple(c.strip().lower() for c in row)
            if norm in seen_rows and any(norm):
                issues.append(
                    ValidationIssue(
                        "warning",
                        "DUPLICATE_ROW",
                        f"Duplicate row detected at row {idx}",
                        row_number=idx,
                    )
                )
            seen_rows.add(norm)

            if len(row) != len(headers):
                issues.append(
                    ValidationIssue(
                        "warning",
                        "COLUMN_COUNT_MISMATCH",
                        f"Row {idx} has {len(row)} cells, expected {len(headers)}",
                        row_number=idx,
                    )
                )

        # Domain-specific checks
        if inferred_type == "pricing":
            issues.extend(self._check_pricing_table(tbl))
        elif inferred_type == "itinerary":
            issues.extend(self._check_itinerary_table(tbl))
        elif inferred_type == "cancellation":
            issues.extend(self._check_cancellation_table(tbl))

        has_errors = any(i.severity == "error" for i in issues)
        has_warnings = any(i.severity == "warning" for i in issues)
        status = "failed" if has_errors else ("warning" if has_warnings else "verified")
        return ValidationResult(
            is_valid=not has_errors,
            overall_status=status,
            issues=issues,
            table_type=inferred_type,
        )

    def _check_pricing_table(self, table: ExtractedTable) -> List[ValidationIssue]:
        issues: List[ValidationIssue] = []
        price_col = DataNormalizer._find_col(
            table.headers, ("price", "amount", "fare", "cost", "rate", "tariff")
        )
        if price_col is None:
            return issues

        parsed_prices: List[PricingData] = []
        for idx, row in enumerate(table.rows, start=1):
            if price_col >= len(row):
                continue
            raw_val = row[price_col]
            amt = DataNormalizer.parse_indian_number(raw_val)
            if amt is None:
                issues.append(
                    ValidationIssue(
                        "error",
                        "INVALID_PRICE_VALUE",
                        f"Non-numeric price '{raw_val}' at row {idx}",
                        row_number=idx,
                        column=table.headers[price_col],
                    )
                )
                continue
            if amt <= Decimal("0"):
                issues.append(
                    ValidationIssue(
                        "error",
                        "NON_POSITIVE_PRICE",
                        f"Price must be positive, got {amt} at row {idx}",
                        row_number=idx,
                        column=table.headers[price_col],
                    )
                )
            elif amt > Decimal("5000000"):
                issues.append(
                    ValidationIssue(
                        "warning",
                        "SUSPICIOUSLY_HIGH_PRICE",
                        f"Unusually high price {amt} at row {idx}",
                        row_number=idx,
                    )
                )
            label = row[0] if row else ""
            p_type, occ = DataNormalizer._infer_price_type(label)
            parsed_prices.append(
                PricingData(
                    price_type=p_type,
                    amount=amt,
                    occupancy_type=occ,
                    row_number=idx,
                )
            )

        issues.extend(self._check_price_consistency(parsed_prices))
        return issues

    @staticmethod
    def _check_price_consistency(prices: List[PricingData]) -> List[ValidationIssue]:
        issues: List[ValidationIssue] = []
        adult_prices = [
            p.amount
            for p in prices
            if p.price_type in ("adult_per_person", "double_occ")
        ]
        child_prices = [p.amount for p in prices if p.price_type == "child"]
        single_prices = [p.amount for p in prices if p.price_type == "single_occ"]

        if adult_prices and child_prices:
            min_adult = min(adult_prices)
            for cp in child_prices:
                if cp > min_adult:
                    issues.append(
                        ValidationIssue(
                            "error",
                            "PRICE_INCONSISTENCY",
                            f"Child price ({cp}) exceeds adult/double price ({min_adult})",
                        )
                    )

        if adult_prices and single_prices:
            min_adult = min(adult_prices)
            for sp in single_prices:
                if sp < min_adult:
                    issues.append(
                        ValidationIssue(
                            "warning",
                            "SINGLE_OCC_LOWER_THAN_DOUBLE",
                            f"Single occupancy price ({sp}) is lower than double/adult price ({min_adult})",
                        )
                    )
        return issues

    def _check_itinerary_table(self, table: ExtractedTable) -> List[ValidationIssue]:
        issues: List[ValidationIssue] = []
        day_col = DataNormalizer._find_col(table.headers, ("day",))
        if day_col is None:
            return issues

        days_seen: List[int] = []
        for idx, row in enumerate(table.rows, start=1):
            if day_col >= len(row):
                continue
            m = DataNormalizer._DAY_RE.search(row[day_col])
            if not m:
                issues.append(
                    ValidationIssue(
                        "error",
                        "INVALID_DAY_NUMBER",
                        f"Invalid day value '{row[day_col]}' at row {idx}",
                        row_number=idx,
                        column=table.headers[day_col],
                    )
                )
                continue
            day_num = int(m.group(1))
            if day_num <= 0:
                issues.append(
                    ValidationIssue(
                        "error",
                        "NON_POSITIVE_DAY",
                        f"Day number must be >= 1, got {day_num}",
                        row_number=idx,
                    )
                )
            days_seen.append(day_num)

        if days_seen and days_seen != sorted(days_seen):
            issues.append(
                ValidationIssue(
                    "warning",
                    "OUT_OF_ORDER_DAYS",
                    f"Itinerary days are not in ascending order: {days_seen}",
                )
            )
        return issues

    def _check_cancellation_table(self, table: ExtractedTable) -> List[ValidationIssue]:
        issues: List[ValidationIssue] = []
        pct_col = DataNormalizer._find_col(
            table.headers, ("charge", "deduction", "percent", "%")
        )
        if pct_col is None:
            return issues
        for idx, row in enumerate(table.rows, start=1):
            if pct_col >= len(row):
                continue
            val = DataNormalizer.parse_indian_number(row[pct_col])
            if val is None or val < Decimal("0") or val > Decimal("100"):
                issues.append(
                    ValidationIssue(
                        "error",
                        "INVALID_PERCENTAGE",
                        f"Cancellation charge must be 0-100%, got '{row[pct_col]}' at row {idx}",
                        row_number=idx,
                    )
                )
        return issues

    def validate_pricing(self, prices: List[PricingData]) -> ValidationResult:
        issues: List[ValidationIssue] = []
        if not prices:
            issues.append(ValidationIssue("error", "NO_PRICES", "No pricing rows provided"))
            return ValidationResult(False, "failed", issues, "pricing")

        for idx, p in enumerate(prices, start=1):
            if p.amount <= Decimal("0"):
                issues.append(
                    ValidationIssue("error", "NON_POSITIVE_PRICE", f"Invalid price {p.amount}", row_number=idx)
                )
        issues.extend(self._check_price_consistency(prices))
        has_errors = any(i.severity == "error" for i in issues)
        has_warnings = any(i.severity == "warning" for i in issues)
        status = "failed" if has_errors else ("warning" if has_warnings else "verified")
        return ValidationResult(not has_errors, status, issues, "pricing")

    def validate_itinerary(self, days: List[ItineraryData]) -> ValidationResult:
        issues: List[ValidationIssue] = []
        if not days:
            issues.append(ValidationIssue("error", "NO_ITINERARY", "No itinerary rows provided"))
            return ValidationResult(False, "failed", issues, "itinerary")
        for idx, d in enumerate(days, start=1):
            if d.day_number <= 0:
                issues.append(
                    ValidationIssue("error", "NON_POSITIVE_DAY", f"Invalid day {d.day_number}", row_number=idx)
                )
        has_errors = any(i.severity == "error" for i in issues)
        return ValidationResult(not has_errors, "failed" if has_errors else "verified", issues, "itinerary")
