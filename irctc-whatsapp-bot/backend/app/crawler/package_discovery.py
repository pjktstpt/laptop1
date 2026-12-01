"""Package discovery — finds all tour-package listing pages and extracts stubs."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.config import get_settings
from app.crawler.url_validator import URLValidator
from app.crawler.website_crawler import WebsiteCrawler

logger = logging.getLogger(__name__)

CATEGORIES: list[str] = [
    "domestic",
    "international",
    "pilgrimage",
    "rail",
    "air",
    "bharat-gaurav",
]

CATEGORY_PATHS: list[tuple[str, str]] = [
    ("domestic", "/tourPackage/domestic"),
    ("international", "/tourPackage/international"),
    ("pilgrimage", "/tourPackage/pilgrimage"),
    ("rail", "/tourPackage/rail"),
    ("air", "/tourPackage/air"),
    ("bharat-gaurav", "/tourPackage/bharatgaurav"),
]


@dataclass
class PackageStub:
    """Minimal information about a tour package discovered on a listing page."""

    url: str
    name: str
    category: str
    code: str
    destination: Optional[str] = None


_PACKAGE_LINK_SELECTORS: list[str] = [
    "a.package-card",
    "a.tour-card",
    "div.package-item a",
    "div.tour-item a",
    "li.package a",
    "a[href*='/package/']",
    "a[href*='/tour/']",
    ".package-card a",
    ".tour-item a",
    "a.view-details",
    "a.btn-details",
]

_NEXT_PAGE_SELECTORS: list[str] = [
    "a.next",
    "a[rel='next']",
    "li.next a",
    "a[aria-label='Next page']",
]


class PackageDiscovery:
    """Discovers tour packages from IRCTC Tourism listing pages."""

    def __init__(
        self,
        crawler: Optional[WebsiteCrawler] = None,
        validator: Optional[URLValidator] = None,
        categories: Optional[list[str]] = None,
        mock_mode: Optional[bool] = None,
        fixtures_dir: Path | str | None = None,
    ) -> None:
        settings = get_settings()
        self.crawler = crawler or WebsiteCrawler()
        self.validator = validator or URLValidator()
        self.categories = categories or CATEGORIES
        self.mock_mode = (
            mock_mode
            if mock_mode is not None
            else (self.crawler.mock_mode or not settings.crawler_enabled)
        )
        self.fixtures_dir = (
            Path(fixtures_dir)
            if fixtures_dir
            else (Path(__file__).parent.parent.parent / "tests" / "fixtures")
        )
        self.fixture_dir = self.fixtures_dir

    # ------------------------------------------------------------------
    # Public API (sync + async)
    # ------------------------------------------------------------------

    def discover(self) -> list[PackageStub]:
        """Return all validated :class:`PackageStub` objects from all categories."""
        if self.mock_mode:
            return self._load_mock_packages()

        stubs: list[PackageStub] = []
        for category in self.categories:
            try:
                cat_stubs = list(self._discover_category(category))
                logger.info("Category '%s': discovered %d packages.", category, len(cat_stubs))
                stubs.extend(cat_stubs)
            except Exception as exc:  # noqa: BLE001
                logger.error("Error discovering category '%s': %s", category, exc)

        return self._validate_and_dedup(stubs)

    async def discover_all(self) -> list[PackageStub]:
        """Async package discovery across all categories."""
        if self.mock_mode:
            return self._load_mock_packages()

        all_packages: list[PackageStub] = []
        seen_codes: set[str] = set()

        for category, path in CATEGORY_PATHS:
            try:
                url = f"{self.crawler.base_url}{path}"
                html = await self.crawler.fetch_page(url)
                if not html:
                    continue
                for pkg in self._parse_package_list(html, category):
                    if pkg.code not in seen_codes:
                        seen_codes.add(pkg.code)
                        all_packages.append(pkg)
            except Exception as exc:  # noqa: BLE001
                logger.error("Category discovery failed for %s: %s", category, exc)

        return all_packages

    # ------------------------------------------------------------------
    # Private helpers — real crawling
    # ------------------------------------------------------------------

    def _validate_and_dedup(self, stubs: list[PackageStub]) -> list[PackageStub]:
        seen: set[str] = set()
        validated: list[PackageStub] = []
        for stub in stubs:
            if stub.url in seen:
                continue
            seen.add(stub.url)
            full_url = self.crawler.absolute_url(stub.url)
            result = self.validator.validate(full_url)
            if result.is_valid:
                validated.append(stub)
            else:
                logger.warning("Dropping invalid URL %s: %s", full_url, result.reason)
        logger.info("Total validated packages discovered: %d", len(validated))
        return validated

    def _discover_category(self, category: str) -> Iterator[PackageStub]:
        url: str | None = f"{self.crawler.base_url}/{category}"
        visited: set[str] = set()

        while url:
            if url in visited:
                break
            visited.add(url)

            try:
                response = self.crawler.get(url)
            except Exception as exc:  # noqa: BLE001
                logger.error("Failed to fetch listing page %s: %s", url, exc)
                break

            soup = BeautifulSoup(response.text, "lxml")
            for stub in self._extract_links(soup, category):
                yield stub

            url = self._find_next_page(soup, url)

    def _parse_package_list(self, html: str, category: str) -> list[PackageStub]:
        soup = BeautifulSoup(html, "lxml")
        return self._validate_and_dedup(list(self._extract_links(soup, category)))

    def _extract_links(self, soup: BeautifulSoup, category: str) -> Iterator[PackageStub]:
        seen_hrefs: set[str] = set()
        for selector in _PACKAGE_LINK_SELECTORS:
            try:
                links = soup.select(selector)
            except Exception:  # noqa: BLE001
                continue
            for a_tag in links:
                href = a_tag.get("href", "").strip()
                if not href or href in seen_hrefs:
                    continue
                seen_hrefs.add(href)

                name = a_tag.get_text(strip=True) or a_tag.get("title", "") or href
                code = self._extract_code(href) or href.rsplit("/", 1)[-1]
                yield PackageStub(url=href, name=name, category=category, code=code)

    @staticmethod
    def _extract_code(href: str) -> str:
        path = urlparse(href).path.strip("/")
        parts = path.split("/")
        return parts[-1].upper().replace("-", "_") if parts and parts[-1] else href

    def _find_next_page(self, soup: BeautifulSoup, current_url: str) -> str | None:
        for selector in _NEXT_PAGE_SELECTORS:
            try:
                a_tag = soup.select_one(selector)
            except Exception:  # noqa: BLE001
                continue
            if a_tag:
                href = a_tag.get("href", "").strip()
                if href and href != current_url:
                    return urljoin(current_url, href)
        return None

    # ------------------------------------------------------------------
    # Mock mode
    # ------------------------------------------------------------------

    def _load_mock_packages(self) -> list[PackageStub]:
        mock_file = self.fixtures_dir / "mock_packages.json"
        if not mock_file.exists():
            logger.warning("Mock packages file not found: %s — using defaults", mock_file)
            return self._get_default_mock_packages()

        with mock_file.open(encoding="utf-8") as fh:
            raw: list[dict] = json.load(fh)

        stubs: list[PackageStub] = []
        for item in raw:
            stub = PackageStub(
                url=item["url"],
                name=item["name"],
                category=item["category"],
                code=item["code"],
                destination=item.get("destination"),
            )
            full_url = (
                self.crawler.absolute_url(stub.url) if stub.url.startswith("/") else stub.url
            )
            if full_url.startswith("http"):
                result = self.validator.validate(full_url)
                if not result.is_valid:
                    logger.warning("Mock URL invalid (%s): %s", result.reason, stub.url)
                    continue
            stubs.append(stub)

        logger.info("Loaded %d mock packages from fixture.", len(stubs))
        return stubs

    @staticmethod
    def _get_default_mock_packages() -> list[PackageStub]:
        return [
            PackageStub(
                url="/package/TEST-GOA-001",
                name="TEST DATA - Goa Beach Paradise Tour",
                category="domestic",
                code="TEST-GOA-001",
                destination="Goa",
            ),
            PackageStub(
                url="/package/TEST-KASHI-001",
                name="TEST DATA - Kashi Yatra Pilgrimage",
                category="pilgrimage",
                code="TEST-KASHI-001",
                destination="Varanasi",
            ),
            PackageStub(
                url="/package/TEST-KERALA-001",
                name="TEST DATA - Kerala Backwaters Tour",
                category="domestic",
                code="TEST-KERALA-001",
                destination="Kerala",
            ),
            PackageStub(
                url="/package/TEST-SHIMLA-001",
                name="TEST DATA - Shimla Manali Hill Tour",
                category="domestic",
                code="TEST-SHIMLA-001",
                destination="Shimla",
            ),
            PackageStub(
                url="/package/TEST-RAJASTHAN-001",
                name="TEST DATA - Royal Rajasthan Heritage Tour",
                category="domestic",
                code="TEST-RAJASTHAN-001",
                destination="Rajasthan",
            ),
        ]
