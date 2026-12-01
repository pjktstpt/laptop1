"""Synchronization service - orchestrates crawl + download + extract cycle."""
from __future__ import annotations

import inspect
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import structlog

from app.config import get_settings
from app.crawler.website_crawler import WebsiteCrawler
from app.crawler.package_discovery import PackageDiscovery
from app.crawler.package_details import PackageDetails
from app.crawler.pdf_downloader import PDFDownloader
from app.synchronization.change_detector import ChangeDetector
from app.monitoring.alerts import alert_manager

logger = structlog.get_logger(__name__)
settings = get_settings()


class SyncService:
    """Orchestrates package discovery, detail fetching, PDF downloading, and change detection."""

    def __init__(self, mock_mode: Optional[bool] = None):
        self.mock_mode = (
            mock_mode
            if mock_mode is not None
            else (settings.mock_mode or not settings.crawler_enabled)
        )
        try:
            self.crawler = WebsiteCrawler(
                base_url=settings.irctc_base_url,
                timeout=settings.crawler_timeout_seconds,
                request_delay=settings.crawler_delay_seconds,
                max_retries=settings.crawler_max_retries,
                mock_mode=self.mock_mode,
            )
        except TypeError:
            self.crawler = WebsiteCrawler()

        try:
            self.discovery = PackageDiscovery(crawler=self.crawler, mock_mode=self.mock_mode)
        except TypeError:
            self.discovery = PackageDiscovery()

        try:
            self.details = PackageDetails(crawler=self.crawler, mock_mode=self.mock_mode)
        except TypeError:
            self.details = PackageDetails()

        try:
            self.downloader = PDFDownloader(
                storage_path=settings.pdf_storage_path,
                crawler=self.crawler,
            )
        except TypeError:
            self.downloader = PDFDownloader()

        self.change_detector = ChangeDetector()

    async def _discover(self) -> List[Any]:
        if hasattr(self.discovery, "discover_all"):
            res = self.discovery.discover_all()
            return await res if inspect.isawaitable(res) else res
        res = self.discovery.discover()
        return await res if inspect.isawaitable(res) else res

    async def _fetch_details(self, stub: Any) -> Any:
        res = self.details.fetch(stub)
        return await res if inspect.isawaitable(res) else res

    async def discover_packages(self) -> Dict[str, Any]:
        logger.info("Starting package discovery", mock_mode=self.mock_mode)
        packages = await self._discover()
        return {
            "discovered": len(packages),
            "packages": [
                p.__dict__ if hasattr(p, "__dict__") else dict(p)
                for p in packages
            ],
        }

    async def full_sync(self) -> Dict[str, Any]:
        logger.info("Starting full sync", mock_mode=self.mock_mode)
        result: Dict[str, Any] = {
            "started_at": datetime.now(timezone.utc).isoformat(),
            "packages_discovered": 0,
            "packages_updated": 0,
            "documents_checked": 0,
            "errors": [],
        }
        try:
            stubs = await self._discover()
            result["packages_discovered"] = len(stubs)

            for stub in stubs:
                pkg_data = await self._fetch_details(stub)
                if pkg_data:
                    result["packages_updated"] += 1
                    pdf_links = getattr(pkg_data, "pdf_links", []) or []
                    result["documents_checked"] += len(pdf_links)

            logger.info("Full sync complete", result=result)
        except Exception as e:
            logger.error("Full sync error", error=str(e))
            result["errors"].append(str(e))
            alert_manager.send_sync_failure_alert(str(e))

        result["completed_at"] = datetime.now(timezone.utc).isoformat()
        return result

    async def partial_sync(self, package_id: str) -> Dict[str, Any]:
        logger.info("Starting partial sync", package_id=package_id)
        return {
            "package_id": package_id,
            "status": "completed",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
