"""Base website crawler with retry, throttling, robots.txt support, and mock mode."""

from __future__ import annotations

import asyncio
import logging
import time
import urllib.robotparser
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar
from urllib.parse import urljoin, urlparse

import requests
from requests import Response, Session
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from app.config import get_settings

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


def exponential_backoff_retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    backoff_factor: float = 2.0,
    exceptions: tuple[type[Exception], ...] = (requests.RequestException,),
) -> Callable[[F], F]:
    """Decorator that retries a function with exponential backoff on failure."""

    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            delay = base_delay
            last_exc: Exception | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    if attempt == max_attempts:
                        logger.error(
                            "All %d attempts failed for %s: %s",
                            max_attempts,
                            func.__qualname__,
                            exc,
                        )
                        raise
                    sleep_time = min(delay, max_delay)
                    logger.warning(
                        "Attempt %d/%d failed for %s (%s). Retrying in %.1fs...",
                        attempt,
                        max_attempts,
                        func.__qualname__,
                        exc,
                        sleep_time,
                    )
                    time.sleep(sleep_time)
                    delay *= backoff_factor
            raise RuntimeError("Should not reach here") from last_exc

        return wrapper  # type: ignore[return-value]

    return decorator


class WebsiteCrawler:
    """Base crawler for IRCTC Tourism website (or local fixtures in mock mode)."""

    DEFAULT_HEADERS: dict[str, str] = {
        "User-Agent": "Mozilla/5.0 (compatible; IRCTCTourismBot/1.0; +informational)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept-Encoding": "gzip, deflate, br",
    }

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        request_delay: Optional[float] = None,
        min_delay: Optional[float] = None,
        max_retries: Optional[int] = None,
        mock_mode: Optional[bool] = None,
        fixtures_dir: Path | str | None = None,
    ) -> None:
        settings = get_settings()
        resolved_base = base_url if base_url is not None else settings.irctc_base_url
        self.base_url = resolved_base.rstrip("/")
        self.timeout = timeout if timeout is not None else settings.crawler_timeout_seconds
        delay = min_delay if min_delay is not None else request_delay
        self.request_delay = delay if delay is not None else settings.crawler_delay_seconds
        self.min_delay = self.request_delay
        self.max_retries = max_retries if max_retries is not None else settings.crawler_max_retries
        self.mock_mode = (
            mock_mode
            if mock_mode is not None
            else (settings.mock_mode or not settings.crawler_enabled)
        )
        self.fixtures_dir = (
            Path(fixtures_dir)
            if fixtures_dir
            else Path(__file__).parent.parent.parent / "tests" / "fixtures"
        )
        self.fixture_dir = self.fixtures_dir
        self.headers = dict(self.DEFAULT_HEADERS)

        self._last_request_time: float = 0.0
        self._robots_parser: urllib.robotparser.RobotFileParser | None = None
        self._session: Session | None = None

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    def _get_session(self) -> Session:
        if self._session is None:
            self._session = Session()
            self._session.headers.update(self.DEFAULT_HEADERS)

            retry_adapter = HTTPAdapter(
                max_retries=Retry(
                    total=self.max_retries,
                    backoff_factor=0.5,
                    status_forcelist=[500, 502, 503, 504],
                    allowed_methods=["GET"],
                )
            )
            self._session.mount("https://", retry_adapter)
            self._session.mount("http://", retry_adapter)
        return self._session

    def close(self) -> None:
        if self._session:
            self._session.close()
            self._session = None

    def __enter__(self) -> "WebsiteCrawler":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Rate limiting
    # ------------------------------------------------------------------

    def _throttle(self) -> None:
        """Block until the minimum request delay has elapsed."""
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self.request_delay:
            time.sleep(self.request_delay - elapsed)

    async def _async_throttle(self) -> None:
        """Async wait until the minimum request delay has elapsed."""
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self.min_delay:
            await asyncio.sleep(self.min_delay - elapsed)
        self._last_request_time = time.monotonic()

    # ------------------------------------------------------------------
    # robots.txt
    # ------------------------------------------------------------------

    def _load_robots(self) -> None:
        if self._robots_parser is not None:
            return
        robots_url = f"{self.base_url}/robots.txt"
        self._robots_parser = urllib.robotparser.RobotFileParser()
        self._robots_parser.set_url(robots_url)
        try:
            self._robots_parser.read()
            logger.debug("robots.txt loaded from %s", robots_url)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Could not load robots.txt from %s: %s — will allow all.", robots_url, exc
            )

    def is_allowed(self, url: str) -> bool:
        """Check whether our user-agent is allowed to crawl *url*."""
        if self.mock_mode:
            return True
        self._load_robots()
        assert self._robots_parser is not None
        return self._robots_parser.can_fetch(self.DEFAULT_HEADERS["User-Agent"], url)

    # ------------------------------------------------------------------
    # HTTP fetching (sync + async, real + mock)
    # ------------------------------------------------------------------

    @exponential_backoff_retry(max_attempts=3)
    def get(self, url: str, **kwargs: Any) -> Response:
        """Fetch a URL respecting throttle + robots rules."""
        if self.mock_mode:
            return self._mock_get(url)

        if not self.is_allowed(url):
            raise PermissionError(f"robots.txt disallows crawling: {url}")

        self._throttle()
        session = self._get_session()
        logger.debug("GET %s", url)
        try:
            response = session.get(url, timeout=self.timeout, **kwargs)
            response.raise_for_status()
            return response
        finally:
            self._last_request_time = time.monotonic()

    async def fetch_page(self, url: str) -> Optional[str]:
        """Async fetch returning HTML text (or local fixture in mock mode)."""
        if self.mock_mode:
            return self._load_fixture(url)

        await self._async_throttle()
        try:
            import httpx  # optional at import time; standard in requirements.txt

            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                resp = await client.get(url, headers=self.headers)
                resp.raise_for_status()
                logger.info("Fetched page %s (status=%d)", url, resp.status_code)
                return resp.text
        except ImportError:
            resp = await asyncio.to_thread(self.get, url)
            return resp.text

    def _load_fixture(self, url: str) -> Optional[str]:
        path = urlparse(url).path.strip("/")
        filename = path.replace("/", "_") + ".html" if path else "index.html"
        candidates = [
            self.fixtures_dir / "html" / filename,
            self.fixtures_dir / filename,
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate.read_text(encoding="utf-8")
        logger.warning("No fixture found for URL %s", url)
        return None

    def _mock_get(self, url: str) -> Response:
        """Return a fake Response from a local fixture file."""
        html = self._load_fixture(url)
        if html is None:
            index_candidate = self.fixtures_dir / "html" / "index.html"
            if index_candidate.exists():
                html = index_candidate.read_text(encoding="utf-8")
            else:
                html = f"<html><body><p>Mock fixture not found for {url}</p></body></html>"

        resp = requests.Response()
        resp.status_code = 200
        resp._content = html.encode("utf-8")  # noqa: SLF001
        resp.headers["Content-Type"] = "text/html; charset=utf-8"
        resp.url = url
        return resp

    def absolute_url(self, href: str) -> str:
        """Resolve *href* against :attr:`base_url`."""
        return urljoin(self.base_url + "/", href.lstrip("/")) if not href.startswith("http") else href
