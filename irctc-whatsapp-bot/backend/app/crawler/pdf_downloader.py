"""PDF Downloader — validates, downloads, hashes, and version-tracks PDF files."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.config import get_settings
from app.crawler.url_validator import URLValidator
from app.crawler.website_crawler import WebsiteCrawler

logger = logging.getLogger(__name__)


@dataclass
class DownloadResult:
    """Outcome of a single PDF download attempt."""

    file_path: Path
    sha256_hash: str
    file_size: int
    is_new: bool
    version: int
    package_code: str
    source_url: str = ""


class PDFDownloader:
    """Downloads PDF brochures from IRCTC Tourism and maintains version history.

    Files are saved as: ``<storage_path>/<PACKAGE_CODE>_v<version>.pdf``
    A file is only written when its SHA-256 differs from all previously stored
    versions, so a re-crawl never duplicates content.
    """

    def __init__(
        self,
        storage_path: Path | str | None = None,
        crawler: Optional[WebsiteCrawler] = None,
        validator: Optional[URLValidator] = None,
        chunk_size: int = 65_536,
    ) -> None:
        settings = get_settings()
        self.storage_path = Path(storage_path or settings.pdf_storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.crawler = crawler or WebsiteCrawler()
        self.validator = validator or URLValidator()
        self.chunk_size = chunk_size

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def download(self, pdf_url: str, package_code: str) -> DownloadResult:
        """Download *pdf_url* for *package_code*, skipping if already stored."""
        result = self.validator.validate_download_url(pdf_url)
        if not result.is_valid:
            raise ValueError(f"PDF URL validation failed: {result.reason} — {pdf_url}")

        logger.info("Downloading PDF: %s (package=%s)", pdf_url, package_code)
        content, sha256_hash = self._fetch_and_hash(pdf_url)
        return self.save_bytes(content, package_code, source_url=pdf_url, sha256_hash=sha256_hash)

    async def download_async(
        self, package_code: str, pdf_url: str
    ) -> Optional[DownloadResult]:
        """Async variant returning None on error or validation failure."""
        result = self.validator.validate_pdf_url(pdf_url)
        if not result.is_valid:
            logger.error("Invalid PDF URL %s: %s", pdf_url, result.reason)
            return None

        try:
            import httpx

            async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
                resp = await client.get(
                    pdf_url, headers={"User-Agent": "IRCTCTourismBot/1.0"}
                )
                resp.raise_for_status()
                content = resp.content
        except ImportError:
            try:
                content, _ = self._fetch_and_hash(pdf_url)
            except Exception as exc:  # noqa: BLE001
                logger.error("PDF download failed for %s: %s", pdf_url, exc)
                return None
        except Exception as exc:  # noqa: BLE001
            logger.error("PDF download failed for %s: %s", pdf_url, exc)
            return None

        return self.save_bytes(content, package_code, source_url=pdf_url)

    def save_bytes(
        self,
        content: bytes,
        package_code: str,
        source_url: str = "",
        sha256_hash: Optional[str] = None,
    ) -> DownloadResult:
        """Persist PDF bytes with SHA-256 deduplication and non-destructive versioning."""
        sha256 = sha256_hash or hashlib.sha256(content).hexdigest()
        file_size = len(content)

        existing_path, existing_version = self._find_existing_hash(package_code, sha256)
        if existing_path is not None:
            logger.info(
                "PDF already stored as %s (hash match) — skipping write.",
                existing_path.name,
            )
            return DownloadResult(
                file_path=existing_path,
                sha256_hash=sha256,
                file_size=file_size,
                is_new=False,
                version=existing_version,
                package_code=package_code,
                source_url=source_url,
            )

        new_version = self._next_version(package_code)
        safe_code = self._sanitize(package_code)
        dest = self.storage_path / f"{safe_code}_v{new_version:03d}.pdf"
        dest.write_bytes(content)

        (self.storage_path / f"{safe_code}_v{new_version:03d}.sha256").write_text(
            sha256, encoding="ascii"
        )

        logger.info("Saved new PDF version %d -> %s (%d bytes)", new_version, dest.name, file_size)
        return DownloadResult(
            file_path=dest,
            sha256_hash=sha256,
            file_size=file_size,
            is_new=True,
            version=new_version,
            package_code=package_code,
            source_url=source_url,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _fetch_and_hash(self, url: str) -> tuple[bytes, str]:
        """Stream-download *url* and return (content_bytes, sha256_hex)."""
        session = self.crawler._get_session()  # noqa: SLF001
        with session.get(url, stream=True, timeout=self.crawler.timeout) as response:
            response.raise_for_status()
            hasher = hashlib.sha256()
            chunks: list[bytes] = []
            for chunk in response.iter_content(chunk_size=self.chunk_size):
                if chunk:
                    hasher.update(chunk)
                    chunks.append(chunk)
        return b"".join(chunks), hasher.hexdigest()

    def _find_existing_hash(
        self, package_code: str, sha256_hash: str
    ) -> tuple[Path | None, int]:
        """Return (path, version) of an existing file with *sha256_hash*, else (None, 0)."""
        prefix = self._sanitize(package_code)
        for hash_file in sorted(self.storage_path.glob(f"{prefix}_v*.sha256")):
            stored = hash_file.read_text(encoding="ascii").strip()
            if stored == sha256_hash:
                pdf_path = hash_file.with_suffix(".pdf")
                if pdf_path.exists():
                    return pdf_path, self._version_from_name(hash_file.stem)

        for pdf_file in sorted(self.storage_path.glob(f"{prefix}_v*.pdf")):
            if self.compute_sha256(pdf_file) == sha256_hash:
                return pdf_file, self._version_from_name(pdf_file.stem)

        return None, 0

    def _next_version(self, package_code: str) -> int:
        prefix = self._sanitize(package_code)
        existing = list(self.storage_path.glob(f"{prefix}_v*.pdf"))
        if not existing:
            return 1
        versions = [self._version_from_name(p.stem) for p in existing]
        return max(versions) + 1

    @staticmethod
    def _version_from_name(stem: str) -> int:
        match = re.search(r"_v(\d+)$", stem)
        return int(match.group(1)) if match else 1

    @staticmethod
    def _sanitize(code: str) -> str:
        return re.sub(r"[^A-Za-z0-9_\-]", "_", code)

    @staticmethod
    def compute_sha256(path: Path | str) -> str:
        """Compute SHA-256 hex digest of an existing file on disk."""
        hasher = hashlib.sha256()
        with Path(path).open("rb") as fh:
            for chunk in iter(lambda: fh.read(65_536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
