"""Document version manager for non-destructive version tracking and rollback."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Sequence
import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Package, PackageDocument

logger = structlog.get_logger(__name__)


class VersionManager:
    """Manages immutable document versions and safe publish/rollback transitions."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_new_version(
        self,
        package_id: str,
        filename: str,
        sha256_hash: str,
        file_path: Optional[str] = None,
        original_url: Optional[str] = None,
        file_size: Optional[int] = None,
        publish: bool = False,
    ) -> PackageDocument:
        """Create a new document version without deleting previous versions."""
        history = await self.get_version_history(package_id)
        next_version = max((d.version_number for d in history), default=0) + 1

        if publish:
            await self.session.execute(
                update(PackageDocument)
                .where(PackageDocument.package_id == package_id)
                .values(is_current=False)
            )

        doc = PackageDocument(
            package_id=package_id,
            filename=filename,
            original_url=original_url,
            file_path=file_path,
            sha256_hash=sha256_hash,
            file_size=file_size,
            version_number=next_version,
            download_date=datetime.now(timezone.utc),
            is_current=publish,
            extraction_status="pending",
        )
        self.session.add(doc)
        await self.session.flush()
        await self.session.refresh(doc)
        logger.info(
            "Created new document version",
            package_id=package_id,
            version=next_version,
            document_id=doc.id,
        )
        return doc

    async def publish_version(self, document_id: str) -> Optional[PackageDocument]:
        """Mark the given document version as current and update package last_synced_at."""
        res = await self.session.execute(
            select(PackageDocument).where(PackageDocument.id == document_id)
        )
        doc = res.scalar_one_or_none()
        if not doc:
            return None

        await self.session.execute(
            update(PackageDocument)
            .where(PackageDocument.package_id == doc.package_id)
            .values(is_current=False)
        )
        doc.is_current = True

        pkg_res = await self.session.execute(
            select(Package).where(Package.id == doc.package_id)
        )
        pkg = pkg_res.scalar_one_or_none()
        if pkg:
            pkg.last_synced_at = datetime.now(timezone.utc)

        await self.session.flush()
        logger.info("Published document version", document_id=document_id, version=doc.version_number)
        return doc

    async def rollback_version(self, document_id: str) -> Optional[PackageDocument]:
        """Deactivate a failed document version and restore the previous version if available."""
        res = await self.session.execute(
            select(PackageDocument).where(PackageDocument.id == document_id)
        )
        failed_doc = res.scalar_one_or_none()
        if not failed_doc:
            return None

        failed_doc.is_current = False

        prev_res = await self.session.execute(
            select(PackageDocument)
            .where(
                PackageDocument.package_id == failed_doc.package_id,
                PackageDocument.id != failed_doc.id,
                PackageDocument.version_number < failed_doc.version_number,
            )
            .order_by(PackageDocument.version_number.desc())
            .limit(1)
        )
        previous = prev_res.scalar_one_or_none()
        if previous:
            previous.is_current = True
            logger.warning(
                "Rolled back document version",
                failed_id=document_id,
                restored_id=previous.id,
                restored_version=previous.version_number,
            )
        await self.session.flush()
        return previous

    async def get_version_history(self, package_id: str) -> Sequence[PackageDocument]:
        """Return all historical versions for a package, newest first."""
        res = await self.session.execute(
            select(PackageDocument)
            .where(PackageDocument.package_id == package_id)
            .order_by(PackageDocument.version_number.desc())
        )
        return res.scalars().all()
