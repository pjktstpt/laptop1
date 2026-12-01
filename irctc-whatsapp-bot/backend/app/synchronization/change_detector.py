"""Change detector for packages and PDF documents."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
import structlog

logger = structlog.get_logger(__name__)


@dataclass
class ChangeReport:
    new_packages: List[Dict[str, Any]] = field(default_factory=list)
    changed_packages: List[Dict[str, Any]] = field(default_factory=list)
    removed_packages: List[Dict[str, Any]] = field(default_factory=list)
    unchanged_count: int = 0

    @property
    def has_changes(self) -> bool:
        return bool(self.new_packages or self.changed_packages or self.removed_packages)


class ChangeDetector:
    """Detects additions, updates, removals, and PDF content hash changes."""

    @staticmethod
    def _extract_key(item: Any) -> str:
        if isinstance(item, dict):
            return str(item.get("package_code") or item.get("code") or "")
        return str(getattr(item, "package_code", None) or getattr(item, "code", ""))

    @staticmethod
    def _to_dict(item: Any) -> Dict[str, Any]:
        if isinstance(item, dict):
            return item
        return {
            "code": getattr(item, "package_code", None) or getattr(item, "code", ""),
            "name": getattr(item, "name", ""),
            "category": getattr(item, "category", ""),
            "destination": getattr(item, "destination", ""),
            "source_url": getattr(item, "source_url", None) or getattr(item, "url", ""),
        }

    def detect_new_packages(
        self, crawled: Iterable[Any], existing: Iterable[Any]
    ) -> List[Dict[str, Any]]:
        existing_codes = {self._extract_key(e) for e in existing if self._extract_key(e)}
        return [
            self._to_dict(c)
            for c in crawled
            if self._extract_key(c) and self._extract_key(c) not in existing_codes
        ]

    def detect_removed_packages(
        self, crawled: Iterable[Any], existing: Iterable[Any]
    ) -> List[Dict[str, Any]]:
        crawled_codes = {self._extract_key(c) for c in crawled if self._extract_key(c)}
        return [
            self._to_dict(e)
            for e in existing
            if self._extract_key(e) and self._extract_key(e) not in crawled_codes
        ]

    def detect_changed_packages(
        self, crawled: Iterable[Any], existing: Iterable[Any]
    ) -> List[Dict[str, Any]]:
        existing_map = {
            self._extract_key(e): self._to_dict(e)
            for e in existing
            if self._extract_key(e)
        }
        changed: List[Dict[str, Any]] = []
        for item in crawled:
            code = self._extract_key(item)
            if code not in existing_map:
                continue
            c_dict = self._to_dict(item)
            e_dict = existing_map[code]
            if any(
                c_dict.get(field) != e_dict.get(field)
                for field in ("name", "category", "destination", "source_url")
                if c_dict.get(field) is not None
            ):
                changed.append(c_dict)
        return changed

    def compare_packages(
        self, crawled: Iterable[Any], existing: Iterable[Any]
    ) -> ChangeReport:
        crawled_list = list(crawled)
        existing_list = list(existing)
        new_pkgs = self.detect_new_packages(crawled_list, existing_list)
        changed_pkgs = self.detect_changed_packages(crawled_list, existing_list)
        removed_pkgs = self.detect_removed_packages(crawled_list, existing_list)

        existing_codes = {self._extract_key(e) for e in existing_list}
        crawled_codes = {self._extract_key(c) for c in crawled_list}
        common = len(existing_codes & crawled_codes)
        unchanged = max(0, common - len(changed_pkgs))

        return ChangeReport(
            new_packages=new_pkgs,
            changed_packages=changed_pkgs,
            removed_packages=removed_pkgs,
            unchanged_count=unchanged,
        )

    @staticmethod
    def compute_sha256(file_path: str | Path) -> str:
        path = Path(file_path)
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def is_pdf_changed(
        self, new_hash: Optional[str], existing_hash: Optional[str]
    ) -> bool:
        if not new_hash or not existing_hash:
            return True
        return new_hash.lower() != existing_hash.lower()
