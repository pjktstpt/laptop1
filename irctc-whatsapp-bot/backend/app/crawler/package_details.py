"""Package detail scraper — visits individual package pages and extracts data."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from bs4 import BeautifulSoup

from app.config import get_settings
from app.crawler.package_discovery import PackageStub
from app.crawler.website_crawler import WebsiteCrawler

logger = logging.getLogger(__name__)


@dataclass
class PackageData:
    """Structured data extracted from a single package detail page."""

    name: str
    code: str
    category: str
    destination: str
    description: str
    duration: str
    prices: list[dict]
    pdf_links: list[str]
    raw_html: str = field(default="", repr=False)
    source_url: str = ""
    duration_days: Optional[int] = None
    duration_nights: Optional[int] = None
    itinerary: list[dict] = field(default_factory=list)
    inclusions: list[str] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)
    departure_dates: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("raw_html", None)
        return data


_FIELD_SELECTORS: dict[str, list[str]] = {
    "name": [
        "h1.package-name",
        "h1.tour-name",
        ".package-title h1",
        ".tour-title",
        "h1",
    ],
    "destination": [
        ".destination",
        ".package-destination",
        "span.destination",
        ".tour-destination",
    ],
    "description": [
        ".package-description",
        ".tour-description",
        "div.description",
        ".overview",
        "div#overview",
    ],
    "duration": [
        ".duration",
        ".nights-days",
        "span.duration",
        "td.duration",
    ],
}

_PRICE_ROW_SELECTORS: list[str] = [
    "table.price-table tr",
    "table.pricing tr",
    ".price-table tbody tr",
    "div.price-row",
]

_PDF_LINK_SELECTORS: list[str] = [
    "a[href$='.pdf']",
    "a.pdf-link",
    "a.download-brochure",
    "a[href*='pdf']",
]


class PackageDetails:
    """Fetches and parses individual package detail pages."""

    def __init__(
        self,
        crawler: Optional[WebsiteCrawler] = None,
        mock_mode: Optional[bool] = None,
        fixtures_dir: Path | str | None = None,
    ) -> None:
        settings = get_settings()
        self.crawler = crawler or WebsiteCrawler()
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

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def fetch(self, stub: PackageStub) -> PackageData | None:
        """Return a :class:`PackageData` for the given *stub*, or None on error."""
        try:
            if self.mock_mode:
                return self._load_mock(stub)
            return self._fetch_real(stub)
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to fetch package details for %s: %s", stub.code, exc)
            return None

    async def extract_details(
        self, stub_or_url: PackageStub | str, code: Optional[str] = None
    ) -> Optional[dict[str, Any]]:
        """Async helper returning a structured dict for a package stub or URL."""
        if isinstance(stub_or_url, PackageStub):
            stub = stub_or_url
        else:
            derived_code = code or stub_or_url.rstrip("/").split("/")[-1]
            stub = PackageStub(
                url=stub_or_url,
                name=derived_code,
                category="domestic",
                code=derived_code,
            )

        if self.mock_mode:
            data = self._load_mock(stub)
            return data.to_dict() if data else None

        full_url = self.crawler.absolute_url(stub.url)
        html = await self.crawler.fetch_page(full_url)
        if not html:
            return None
        soup = BeautifulSoup(html, "lxml")
        return self._parse(soup, stub, raw_html=html, source_url=full_url).to_dict()

    # ------------------------------------------------------------------
    # Real fetching
    # ------------------------------------------------------------------

    def _fetch_real(self, stub: PackageStub) -> PackageData:
        full_url = self.crawler.absolute_url(stub.url)
        response = self.crawler.get(full_url)
        soup = BeautifulSoup(response.text, "lxml")
        return self._parse(soup, stub, raw_html=response.text, source_url=full_url)

    def _parse(
        self,
        soup: BeautifulSoup,
        stub: PackageStub,
        raw_html: str = "",
        source_url: str = "",
    ) -> PackageData:
        name = self._extract_text(soup, _FIELD_SELECTORS["name"]) or stub.name
        destination = (
            self._extract_text(soup, _FIELD_SELECTORS["destination"])
            or stub.destination
            or stub.category
        )
        description = self._extract_text(soup, _FIELD_SELECTORS["description"]) or ""
        duration = self._extract_text(soup, _FIELD_SELECTORS["duration"]) or ""
        prices = self._extract_prices(soup)
        pdf_links = self._extract_pdf_links(soup)

        return PackageData(
            name=name,
            code=stub.code,
            category=stub.category,
            destination=destination,
            description=description,
            duration=duration,
            prices=prices,
            pdf_links=pdf_links,
            raw_html=raw_html,
            source_url=source_url,
        )

    @staticmethod
    def _extract_text(soup: BeautifulSoup, selectors: list[str]) -> str:
        for sel in selectors:
            try:
                el = soup.select_one(sel)
            except Exception:  # noqa: BLE001
                continue
            if el:
                return el.get_text(separator=" ", strip=True)
        return ""

    @staticmethod
    def _extract_prices(soup: BeautifulSoup) -> list[dict]:
        prices: list[dict] = []
        for selector in _PRICE_ROW_SELECTORS:
            rows = soup.select(selector)
            if not rows:
                continue
            for row in rows:
                cells = [td.get_text(strip=True) for td in row.find_all(["td", "th"])]
                if len(cells) >= 2:
                    prices.append({"raw": cells})
            if prices:
                break
        return prices

    @staticmethod
    def _extract_pdf_links(soup: BeautifulSoup) -> list[str]:
        links: list[str] = []
        seen: set[str] = set()
        for selector in _PDF_LINK_SELECTORS:
            for a_tag in soup.select(selector):
                href = a_tag.get("href", "").strip()
                if href and href not in seen:
                    seen.add(href)
                    links.append(href)
        return links

    # ------------------------------------------------------------------
    # Mock mode
    # ------------------------------------------------------------------

    def _load_mock(self, stub: PackageStub) -> PackageData:
        """Load package details from a JSON fixture file."""
        fixture_file = self.fixtures_dir / f"mock_package_detail_{stub.code}.json"
        if not fixture_file.exists():
            logger.warning("No fixture found for %s, returning minimal stub.", stub.code)
            return PackageData(
                name=stub.name,
                code=stub.code,
                category=stub.category,
                destination=stub.destination or stub.category,
                description="Mock fixture not found.",
                duration="N/A",
                prices=[],
                pdf_links=[],
                source_url=stub.url,
            )

        with fixture_file.open(encoding="utf-8") as fh:
            raw: dict[str, Any] = json.load(fh)

        duration = raw.get("duration")
        days = raw.get("duration_days")
        nights = raw.get("duration_nights")
        if not duration and (days is not None or nights is not None):
            parts = []
            if nights is not None:
                parts.append(f"{nights} Nights")
            if days is not None:
                parts.append(f"{days} Days")
            duration = " / ".join(parts)

        return PackageData(
            name=raw.get("name", stub.name),
            code=raw.get("code", stub.code),
            category=raw.get("category", stub.category),
            destination=raw.get("destination", stub.destination or ""),
            description=raw.get("description", ""),
            duration=duration or "",
            prices=raw.get("prices", []),
            pdf_links=raw.get("pdf_links", []),
            source_url=raw.get("source_url", stub.url),
            duration_days=days,
            duration_nights=nights,
            itinerary=raw.get("itinerary", []),
            inclusions=raw.get("inclusions", []),
            exclusions=raw.get("exclusions", []),
            departure_dates=raw.get("departure_dates", []),
        )
