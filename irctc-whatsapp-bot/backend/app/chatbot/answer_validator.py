"""Pre-send validation for generated answers to prevent hallucinations and cross-package leaks."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Union

import structlog

from app.chatbot.answer_generator import GeneratedAnswer
from app.chatbot.retrieval_engine import RetrievalResult
from app.chatbot.sql_retriever import _MOCK_CATALOG, resolve_mock_slug
from app.config import get_settings

logger = structlog.get_logger(__name__)

_CURRENCY_NUM_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
_LARGE_NUM_RE = re.compile(r"\b([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{4,})(?:\.[0-9]+)?\b")


@dataclass
class ValidationResult:
    is_valid: bool
    issues: List[str] = field(default_factory=list)
    confidence: float = 1.0


class AnswerValidator:
    """Validates generated chatbot responses against retrieved package evidence."""

    def __init__(self, mock_mode: Optional[bool] = None) -> None:
        settings = get_settings()
        self.mock_mode = settings.mock_mode if mock_mode is None else mock_mode

    @staticmethod
    def _collect_numbers(obj: Any, target: Set[str]) -> None:
        if obj is None:
            return
        if isinstance(obj, bool):
            return
        if isinstance(obj, (int, float)):
            target.add(str(int(obj)) if float(obj).is_integer() else f"{float(obj):.2f}")
            target.add(str(obj))
            return
        if isinstance(obj, str):
            for m in re.findall(r"[0-9][0-9,]*(?:\.[0-9]+)?", obj):
                cleaned = m.replace(",", "")
                target.add(cleaned)
                if cleaned.endswith(".0") or cleaned.endswith(".00"):
                    target.add(cleaned.split(".")[0])
            return
        if isinstance(obj, dict):
            for v in obj.values():
                AnswerValidator._collect_numbers(v, target)
            return
        if isinstance(obj, (list, tuple, set)):
            for item in obj:
                AnswerValidator._collect_numbers(item, target)

    @staticmethod
    def _normalize_num(num_str: str) -> str:
        cleaned = num_str.replace(",", "").strip()
        try:
            val = float(cleaned)
            return str(int(val)) if val.is_integer() else f"{val:.2f}"
        except ValueError:
            return cleaned

    def _check_cross_package_leakage(
        self,
        answer_text: str,
        retrieval_result: RetrievalResult,
        expected_package_id: Any,
    ) -> List[str]:
        issues: List[str] = []
        expected_str = str(expected_package_id)

        for section, rows in retrieval_result.structured_data.items():
            for row in rows:
                if row.get("package_id") is not None and str(row["package_id"]) != expected_str:
                    issues.append(f"Cross-package record detected in {section}")
                    break

        for ch in retrieval_result.chunks:
            if ch.get("package_id") is not None and str(ch["package_id"]) != expected_str:
                issues.append("Cross-package chunk detected in retrieval results")
                break

        expected_slug = resolve_mock_slug(expected_package_id)
        if expected_slug:
            answer_lower = answer_text.lower()
            for slug, pkg in _MOCK_CATALOG.items():
                if slug == expected_slug:
                    continue
                other_name = pkg["name"].lower()
                other_code = pkg["package_code"].lower()
                if other_name in answer_lower or other_code in answer_lower:
                    issues.append(
                        f"Cross-package leakage: answer mentions '{pkg['name']}' instead of expected package"
                    )

        return issues

    def validate(
        self,
        answer: Union[GeneratedAnswer, str],
        retrieval_result: RetrievalResult,
        expected_package_id: Any,
    ) -> ValidationResult:
        """Validate answer package consistency, numeric grounding, and sources."""
        issues: List[str] = []

        answer_text = answer.text if isinstance(answer, GeneratedAnswer) else str(answer)
        answer_pkg_id = answer.package_id if isinstance(answer, GeneratedAnswer) else None

        # 1. Package ID consistency
        if expected_package_id is None or str(retrieval_result.package_id) != str(expected_package_id):
            issues.append(
                f"Package ID mismatch: retrieval={retrieval_result.package_id}, expected={expected_package_id}"
            )
        if answer_pkg_id is not None and str(answer_pkg_id) != str(expected_package_id):
            issues.append(
                f"Answer package_id mismatch: answer={answer_pkg_id}, expected={expected_package_id}"
            )

        # 2. Cross-package leakage
        issues.extend(
            self._check_cross_package_leakage(answer_text, retrieval_result, expected_package_id)
        )

        # 3. Grounding check for currency / large numeric values
        allowed_numbers: Set[str] = set()
        self._collect_numbers(retrieval_result.structured_data, allowed_numbers)
        self._collect_numbers(retrieval_result.chunks, allowed_numbers)
        self._collect_numbers(str(expected_package_id), allowed_numbers)

        # Extract numbers that represent prices or large figures
        candidate_numbers: Set[str] = set()
        for m in _CURRENCY_NUM_RE.findall(answer_text):
            candidate_numbers.add(self._normalize_num(m))
        for m in _LARGE_NUM_RE.findall(answer_text):
            norm = self._normalize_num(m)
            # Ignore 4-digit calendar years (2024-2035) if dates exist
            if norm.isdigit() and 2020 <= int(norm) <= 2035:
                continue
            candidate_numbers.add(norm)

        for num in candidate_numbers:
            if num not in allowed_numbers:
                issues.append(f"Unverified numeric value '{num}' not found in retrieved data")

        # 4. Source presence check in live mode when data was retrieved
        if not self.mock_mode and retrieval_result.has_data and not retrieval_result.sources:
            issues.append("Missing source attribution in retrieval result")

        is_valid = len(issues) == 0
        confidence = max(0.0, 1.0 - 0.35 * len(issues)) if issues else 1.0
        return ValidationResult(
            is_valid=is_valid,
            issues=issues,
            confidence=round(confidence, 2),
        )
