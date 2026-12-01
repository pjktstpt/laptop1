"""Tests for website crawler, URL validator, package discovery, and PDF downloader."""
import hashlib
import pytest

from app.crawler.url_validator import URLValidator
from app.crawler.package_discovery import PackageDiscovery
from app.crawler.pdf_downloader import PDFDownloader


def test_url_validator_allows_irctc_domain():
    v = URLValidator()
    res = v.validate_package_url("https://www.irctctourism.com/tourPackage/domestic")
    assert res.is_valid is True


def test_url_validator_blocks_ssrf_and_external_hosts():
    v = URLValidator()
    assert v.validate_package_url("http://127.0.0.1:8000/admin").is_valid is False
    assert v.validate_package_url("http://169.254.169.254/latest/meta-data").is_valid is False
    assert v.validate_package_url("https://evil.example.com/package/1").is_valid is False
    assert v.validate_package_url("file:///etc/passwd").is_valid is False


def test_url_validator_pdf_extension():
    v = URLValidator()
    assert v.validate_pdf_url("https://www.irctctourism.com/brochure/TEST.pdf").is_valid is True
    assert v.validate_pdf_url("https://www.irctctourism.com/brochure/TEST.exe").is_valid is False


@pytest.mark.asyncio
async def test_mock_package_discovery_returns_packages():
    discovery = PackageDiscovery()
    packages = await discovery.discover_all()
    assert len(packages) >= 5
    codes = {p.code for p in packages}
    assert "TEST-GOA-001" in codes
    assert "TEST-KASHI-001" in codes


def test_pdf_downloader_sha256_and_deduplication(tmp_path):
    downloader = PDFDownloader(storage_path=tmp_path)
    sample_bytes = b"%PDF-1.4\n%SYNTHETIC TEST DATA\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    expected_hash = hashlib.sha256(sample_bytes).hexdigest()

    first = downloader.save_bytes(sample_bytes, "TEST-GOA-001", source_url="https://www.irctctourism.com/test.pdf")
    assert first.is_new is True
    assert first.version == 1
    assert first.sha256_hash == expected_hash
    assert first.file_path.exists()

    # Saving identical bytes must detect duplicate and not create v2
    second = downloader.save_bytes(sample_bytes, "TEST-GOA-001", source_url="https://www.irctctourism.com/test.pdf")
    assert second.is_new is False
    assert second.version == 1
    assert second.sha256_hash == expected_hash

    # Saving modified bytes must create v2
    modified_bytes = sample_bytes + b"\n%updated"
    third = downloader.save_bytes(modified_bytes, "TEST-GOA-001", source_url="https://www.irctctourism.com/test.pdf")
    assert third.is_new is True
    assert third.version == 2
