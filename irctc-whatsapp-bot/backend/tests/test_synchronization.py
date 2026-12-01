"""Tests for synchronization change detection, version manager, and sync service."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.database.models import Package, PackageDocument
from app.synchronization.change_detector import ChangeDetector
from app.synchronization.sync_service import SyncService
from app.synchronization.version_manager import VersionManager


def test_change_detector_new_changed_removed():
    detector = ChangeDetector()
    existing = [
        {"code": "GOA-001", "name": "Goa Tour", "category": "domestic", "destination": "Goa"},
        {"code": "OLD-999", "name": "Old Tour", "category": "domestic", "destination": "Delhi"},
    ]
    crawled = [
        {"code": "GOA-001", "name": "Goa Beach Tour", "category": "domestic", "destination": "Goa"},
        {"code": "KER-002", "name": "Kerala Tour", "category": "domestic", "destination": "Kerala"},
    ]

    report = detector.compare_packages(crawled, existing)
    assert report.has_changes is True
    assert [p["code"] for p in report.new_packages] == ["KER-002"]
    assert [p["code"] for p in report.changed_packages] == ["GOA-001"]
    assert [p["code"] for p in report.removed_packages] == ["OLD-999"]
    assert report.unchanged_count == 0


def test_change_detector_pdf_hash(tmp_path: Path):
    detector = ChangeDetector()
    pdf_file = tmp_path / "sample.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 sample content")

    digest = detector.compute_sha256(pdf_file)
    assert len(digest) == 64
    assert detector.is_pdf_changed(digest, digest) is False
    assert detector.is_pdf_changed(digest, "0" * 64) is True


@pytest.mark.asyncio
async def test_version_manager_create_and_rollback():
    session = MagicMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.execute = AsyncMock()

    v1 = PackageDocument(
        id="doc-v1",
        package_id="pkg-1",
        filename="GOA_v1.pdf",
        sha256_hash="hash1",
        version_number=1,
        is_current=True,
    )
    history_res = MagicMock()
    history_res.scalars.return_value.all.return_value = [v1]
    session.execute.return_value = history_res

    vm = VersionManager(session)
    v2 = await vm.create_new_version(
        package_id="pkg-1",
        filename="GOA_v2.pdf",
        sha256_hash="hash2",
        publish=True,
    )
    assert v2.version_number == 2
    assert v2.is_current is True

    # Test rollback
    res_failed = MagicMock()
    res_failed.scalar_one_or_none.return_value = v2
    res_prev = MagicMock()
    res_prev.scalar_one_or_none.return_value = v1
    session.execute.side_effect = [res_failed, res_prev]

    restored = await vm.rollback_version(v2.id)
    assert restored is v1
    assert v1.is_current is True
    assert v2.is_current is False


@pytest.mark.asyncio
async def test_sync_service_mock_mode():
    service = SyncService(mock_mode=True)
    discovered = await service.discover_packages()
    assert "discovered" in discovered
    assert isinstance(discovered["packages"], list)

    sync_res = await service.full_sync()
    assert "started_at" in sync_res
    assert "completed_at" in sync_res
    assert sync_res["errors"] == []
