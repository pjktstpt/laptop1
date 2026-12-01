"""Loader for extracted IRCTC Tourism package data stored in storage/extracted_data/."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

_CACHE: Dict[str, Any] = {"mtime": None, "packages": []}


def _catalog_path() -> Path:
    # backend/app/chatbot/extracted_catalog.py -> repo root -> storage/extracted_data/irctc_mumbai_packages.json
    return Path(__file__).resolve().parents[3] / "storage" / "extracted_data" / "irctc_mumbai_packages.json"


def get_extracted_packages() -> List[Dict[str, Any]]:
    """Load extracted IRCTC packages from JSON, caching by file modification time."""
    path = _catalog_path()
    if not path.exists():
        return []
    try:
        mtime = path.stat().st_mtime
        if _CACHE["mtime"] == mtime and _CACHE["packages"]:
            return _CACHE["packages"]
        data = json.loads(path.read_text(encoding="utf-8"))
        pkgs = data.get("packages", []) if isinstance(data, dict) else []
        _CACHE["mtime"] = mtime
        _CACHE["packages"] = pkgs
        return pkgs
    except Exception:
        return []


def get_extracted_package(package_id: Any) -> Optional[Dict[str, Any]]:
    """Find an extracted package by id or package_code."""
    if package_id is None:
        return None
    key = str(package_id).strip().lower()
    for pkg in get_extracted_packages():
        if str(pkg.get("id", "")).lower() == key or str(pkg.get("code", "")).lower() == key:
            return pkg
    return None


def build_sql_data_for_extracted(pkg: Dict[str, Any]) -> Dict[str, Any]:
    """Convert an extracted IRCTC package summary into SQLRetriever-compatible records."""
    price = pkg.get("starting_price_inr")
    prices = []
    if price is not None:
        prices.append(
            {
                "price_type": "starting_fare",
                "amount": float(price),
                "currency": "INR",
                "occupancy_type": "Starting / Per Person Onwards",
                "notes": f"Duration: {pkg.get('duration', 'N/A')} | Origin: {pkg.get('origin', 'Mumbai')}",
                "source_page": 1,
                "validation_status": "verified",
            }
        )

    inclusions = [
        {"item_description": inc, "category": "package_inclusion", "source_page": 1}
        for inc in pkg.get("inclusions", [])
    ]

    departure_dates = []
    if pkg.get("doj") or pkg.get("frequency"):
        departure_dates.append(
            {
                "departure_date": pkg.get("doj") or "See frequency",
                "boarding_station": pkg.get("origin") or "Mumbai",
                "notes": f"Frequency: {pkg.get('frequency') or 'As per schedule'}",
                "source_page": 1,
                "validation_status": "verified",
            }
        )

    return {
        "name": pkg.get("name", ""),
        "package_code": pkg.get("code", ""),
        "destination": pkg.get("destination", ""),
        "origin": pkg.get("origin", "Mumbai"),
        "duration": pkg.get("duration", ""),
        "prices": prices,
        "itinerary": [],
        "accommodation": [],
        "transport": [],
        "meals": [],
        "inclusions": inclusions,
        "exclusions": [],
        "departure_dates": departure_dates,
        "cancellation_policy": [],
    }


def build_chunks_for_extracted(pkg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build descriptive source chunks for an extracted IRCTC package."""
    code = pkg.get("code", "")
    name = pkg.get("name", "")
    duration = pkg.get("duration", "N/A")
    origin = pkg.get("origin", "Mumbai")
    destination = pkg.get("destination", "N/A")
    frequency = pkg.get("frequency", "N/A")
    doj = pkg.get("doj", "N/A")
    inclusions = ", ".join(pkg.get("inclusions", [])) or "See package details"
    price = pkg.get("starting_price_inr")
    price_str = f"INR {int(price):,}/- onwards" if price is not None else "Check website"
    source_url = pkg.get("source_url", "https://www.irctctourism.com/")

    return [
        {
            "chunk_id": f"{code}-overview",
            "section_name": f"IRCTC Official Package ({code})",
            "page_number": 1,
            "chunk_text": (
                f"{name} ({code}) is a {duration} IRCTC Tourism domestic package. "
                f"Origin: {origin}. Destination: {destination}. "
                f"Starting fare: {price_str}. Frequency: {frequency}. Next DOJ: {doj}. "
                f"Inclusions: {inclusions}. Official link: {source_url}"
            ),
        }
    ]
