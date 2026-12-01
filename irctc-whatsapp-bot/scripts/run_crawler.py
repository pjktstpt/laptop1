"""Run the IRCTC package crawler in mock or configured mode."""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.crawler.package_details import PackageDetails
from app.crawler.package_discovery import PackageDiscovery
from app.crawler.website_crawler import WebsiteCrawler


def main() -> None:
    settings = get_settings()
    mock_mode = settings.mock_mode or not settings.crawler_enabled
    crawler = WebsiteCrawler(
        base_url=settings.irctc_base_url,
        mock_mode=mock_mode,
    )
    discovery = PackageDiscovery(crawler=crawler, mock_mode=mock_mode)
    details = PackageDetails(crawler=crawler, mock_mode=mock_mode)

    stubs = discovery.discover()
    print(f"Discovered {len(stubs)} packages (mock_mode={mock_mode}).")
    for stub in stubs:
        pkg = details.fetch(stub)
        print(json.dumps({"code": stub.code, "name": stub.name, "fetched": pkg is not None}))


if __name__ == "__main__":
    main()
