#!/usr/bin/env python3
"""Fetch official IRCTC Tourism Mumbai-origin packages from IRCTC_SEARCH_URL using Playwright."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402


def parse_cards_from_text(body_text: str, source_url: str) -> list[dict]:
    """Parse package cards from the rendered IRCTC search results text."""
    lines = [ln.strip() for ln in body_text.splitlines() if ln.strip()]
    packages: list[dict] = []

    code_re = re.compile(r"^(WM[A-Z0-9]{2,6}|[A-Z]{2,5}\d{2,4}[A-Z]?)$")
    dur_re = re.compile(r"^\d+N/\d+D$")
    price_re = re.compile(r"₹\s*([\d,]+)\s*/-")

    i = 0
    while i < len(lines):
        if code_re.match(lines[i]):
            code = lines[i]
            duration = ""
            name = ""
            origin = "Mumbai"
            destination = ""
            frequency = ""
            doj = ""
            inclusions: list[str] = []
            price_inr: float | None = None

            j = i + 1
            if j < len(lines) and dur_re.match(lines[j]):
                duration = lines[j]
                j += 1
            if j < len(lines) and lines[j] not in ("Origin", "Destination"):
                name = lines[j]
                j += 1

            while j < len(lines) and j < i + 30:
                ln = lines[j]
                if code_re.match(ln):
                    break
                if ln == "Origin" and j + 2 < len(lines) and lines[j + 1] == ":":
                    origin = lines[j + 2]
                    j += 3
                    continue
                if ln == "Destination" and j + 2 < len(lines) and lines[j + 1] == ":":
                    destination = lines[j + 2]
                    j += 3
                    continue
                if ln == "Frequency" and j + 2 < len(lines) and lines[j + 1] == ":":
                    frequency = lines[j + 2]
                    j += 3
                    continue
                if ln == "DOJ" and j + 2 < len(lines) and lines[j + 1] == ":":
                    doj = lines[j + 2]
                    j += 3
                    continue
                if ln == "Inclusions" and j + 1 < len(lines) and lines[j + 1] == ":":
                    k = j + 2
                    while k < len(lines) and not price_re.search(lines[k]) and not lines[k].startswith("+"):
                        if lines[k] not in ("View Details", "BOOK NOW"):
                            inclusions.append(lines[k])
                        k += 1
                    j = k
                    continue
                m_price = price_re.search(ln)
                if m_price:
                    price_inr = float(m_price.group(1).replace(",", ""))
                if ln == "BOOK NOW":
                    j += 1
                    break
                j += 1

            if name:
                packages.append(
                    {
                        "id": f"irctc-{code.lower()}",
                        "code": code,
                        "package_code": code,
                        "name": name,
                        "duration": duration,
                        "origin": origin,
                        "destination": destination,
                        "frequency": frequency,
                        "doj": doj,
                        "inclusions": inclusions,
                        "starting_price_inr": price_inr,
                        "category": "domestic",
                        "source_url": f"https://www.irctctourism.com/pacakage_description?packageCode={code}",
                        "search_source_url": source_url,
                    }
                )
            i = j
        else:
            i += 1

    return packages


def main() -> int:
    settings = get_settings()
    search_url = settings.irctc_search_url
    out_dir = ROOT_DIR / "storage" / "extracted_data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "irctc_mumbai_packages.json"

    print(f"Fetching packages from: {search_url}")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        page.goto(search_url, wait_until="networkidle", timeout=45000)
        page.wait_for_timeout(3000)
        # Scroll to bottom to ensure all cards render
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1500)
        body_text = page.inner_text("body")
        browser.close()

    packages = parse_cards_from_text(body_text, search_url)
    payload = {
        "source_url": search_url,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total": len(packages),
        "packages": packages,
    }
    out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(packages)} packages to {out_file}")
    for pkg in packages[:10]:
        print(f"  - {pkg['code']}: {pkg['name']} ({pkg['duration']}) | ₹{pkg['starting_price_inr']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
