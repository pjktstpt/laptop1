"""
Repository pattern for all database models.
Provides async CRUD operations and domain-specific queries.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Generic, List, Optional, Sequence, Type, TypeVar

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.models import (
    AuditLog,
    ChatMessage,
    Conversation,
    DepartureDate,
    ExtractionRecord,
    Package,
    PackageDocument,
    SynchronizationLog,
    WhatsAppUser,
)

ModelT = TypeVar("ModelT")


# ─────────────────────────────────────────────────────────────────────────────
# Generic base repository
# ─────────────────────────────────────────────────────────────────────────────
class BaseRepository(Generic[ModelT]):
    def __init__(self, model: Type[ModelT], session: AsyncSession) -> None:
        self.model = model
        self.session = session

    async def get(self, id: str) -> Optional[ModelT]:
        result = await self.session.execute(
            select(self.model).where(self.model.id == id)
        )
        return result.scalar_one_or_none()

    async def get_all(self, skip: int = 0, limit: int = 100) -> Sequence[ModelT]:
        result = await self.session.execute(
            select(self.model).offset(skip).limit(limit)
        )
        return result.scalars().all()

    async def count(self) -> int:
        result = await self.session.execute(select(func.count()).select_from(self.model))
        return result.scalar_one()

    async def create(self, data: Dict[str, Any]) -> ModelT:
        obj = self.model(**data)
        self.session.add(obj)
        await self.session.flush()
        await self.session.refresh(obj)
        return obj

    async def update(self, id: str, data: Dict[str, Any]) -> Optional[ModelT]:
        await self.session.execute(
            update(self.model).where(self.model.id == id).values(**data)
        )
        return await self.get(id)

    async def delete(self, id: str) -> bool:
        obj = await self.get(id)
        if obj is None:
            return False
        await self.session.delete(obj)
        return True


# ─────────────────────────────────────────────────────────────────────────────
# Package repository
# ─────────────────────────────────────────────────────────────────────────────
class PackageRepository(BaseRepository[Package]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Package, session)

    async def get_by_code(self, code: str) -> Optional[Package]:
        result = await self.session.execute(
            select(Package).where(Package.package_code == code)
        )
        return result.scalar_one_or_none()

    async def get_active_packages(self, skip: int = 0, limit: int = 50) -> Sequence[Package]:
        result = await self.session.execute(
            select(Package)
            .where(Package.status == "active")
            .order_by(Package.name)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def count_active(self) -> int:
        result = await self.session.execute(
            select(func.count()).select_from(Package).where(Package.status == "active")
        )
        return result.scalar_one()

    async def search_by_name(
        self,
        query: str,
        category: Optional[str] = None,
        destination: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[Package]:
        conditions = [
            Package.status == "active",
            or_(
                Package.name.ilike(f"%{query}%"),
                Package.description.ilike(f"%{query}%"),
                Package.package_code.ilike(f"%{query}%"),
            ),
        ]
        if category:
            conditions.append(Package.category.ilike(f"%{category}%"))
        if destination:
            conditions.append(Package.destination.ilike(f"%{destination}%"))

        result = await self.session.execute(
            select(Package)
            .where(and_(*conditions))
            .order_by(Package.name)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_with_details(self, package_id: str) -> Optional[Package]:
        result = await self.session.execute(
            select(Package)
            .options(
                selectinload(Package.prices),
                selectinload(Package.itinerary_days),
                selectinload(Package.accommodations),
                selectinload(Package.transport_details),
                selectinload(Package.meals),
                selectinload(Package.inclusions),
                selectinload(Package.exclusions),
                selectinload(Package.departure_dates),
                selectinload(Package.cancellation_policies),
                selectinload(Package.faqs),
            )
            .where(Package.id == package_id)
        )
        return result.scalar_one_or_none()

    async def get_categories(self) -> List[str]:
        result = await self.session.execute(
            select(Package.category)
            .where(and_(Package.status == "active", Package.category.isnot(None)))
            .distinct()
            .order_by(Package.category)
        )
        return [row[0] for row in result.fetchall()]

    async def get_destinations(self) -> List[str]:
        result = await self.session.execute(
            select(Package.destination)
            .where(and_(Package.status == "active", Package.destination.isnot(None)))
            .distinct()
            .order_by(Package.destination)
        )
        return [row[0] for row in result.fetchall()]


# ─────────────────────────────────────────────────────────────────────────────
# Document repository
# ─────────────────────────────────────────────────────────────────────────────
class DocumentRepository(BaseRepository[PackageDocument]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(PackageDocument, session)

    async def get_by_package_id(self, package_id: str) -> Sequence[PackageDocument]:
        result = await self.session.execute(
            select(PackageDocument)
            .where(PackageDocument.package_id == package_id)
            .order_by(PackageDocument.version_number.desc())
        )
        return result.scalars().all()

    async def get_current_version(self, package_id: str) -> Optional[PackageDocument]:
        result = await self.session.execute(
            select(PackageDocument)
            .where(
                and_(
                    PackageDocument.package_id == package_id,
                    PackageDocument.is_current == True,
                )
            )
            .order_by(PackageDocument.version_number.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_by_hash(self, sha256_hash: str) -> Optional[PackageDocument]:
        result = await self.session.execute(
            select(PackageDocument).where(PackageDocument.sha256_hash == sha256_hash)
        )
        return result.scalar_one_or_none()

    async def get_pending_extraction(self, limit: int = 10) -> Sequence[PackageDocument]:
        result = await self.session.execute(
            select(PackageDocument)
            .where(PackageDocument.extraction_status == "pending")
            .order_by(PackageDocument.created_at)
            .limit(limit)
        )
        return result.scalars().all()

    async def update_extraction_status(self, document_id: str, status: str) -> None:
        await self.session.execute(
            update(PackageDocument)
            .where(PackageDocument.id == document_id)
            .values(extraction_status=status)
        )

    async def get_all_with_status(
        self, skip: int = 0, limit: int = 100
    ) -> Sequence[PackageDocument]:
        result = await self.session.execute(
            select(PackageDocument)
            .options(selectinload(PackageDocument.extraction_records))
            .order_by(PackageDocument.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    async def get_extraction_summary(self) -> Dict[str, int]:
        result = await self.session.execute(
            select(PackageDocument.extraction_status, func.count())
            .group_by(PackageDocument.extraction_status)
        )
        return {row[0]: row[1] for row in result.fetchall()}


# ─────────────────────────────────────────────────────────────────────────────
# WhatsApp User repository
# ─────────────────────────────────────────────────────────────────────────────
class WhatsAppUserRepository(BaseRepository[WhatsAppUser]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(WhatsAppUser, session)

    async def get_by_phone(self, phone_number: str) -> Optional[WhatsAppUser]:
        result = await self.session.execute(
            select(WhatsAppUser).where(WhatsAppUser.phone_number == phone_number)
        )
        return result.scalar_one_or_none()

    async def get_by_wa_id(self, wa_id: str) -> Optional[WhatsAppUser]:
        result = await self.session.execute(
            select(WhatsAppUser).where(WhatsAppUser.wa_id == wa_id)
        )
        return result.scalar_one_or_none()

    async def get_or_create(
        self,
        phone_number: str,
        wa_id: str,
        display_name: Optional[str] = None,
    ) -> tuple[WhatsAppUser, bool]:
        user = await self.get_by_wa_id(wa_id)
        if user:
            await self.session.execute(
                update(WhatsAppUser)
                .where(WhatsAppUser.id == user.id)
                .values(last_active_at=datetime.now(timezone.utc))
            )
            return user, False
        user = await self.create({
            "phone_number": phone_number,
            "wa_id": wa_id,
            "display_name": display_name,
        })
        return user, True


# ─────────────────────────────────────────────────────────────────────────────
# Conversation repository
# ─────────────────────────────────────────────────────────────────────────────
class ConversationRepository(BaseRepository[Conversation]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Conversation, session)

    async def get_active_for_user(self, user_id: str) -> Optional[Conversation]:
        result = await self.session.execute(
            select(Conversation)
            .where(
                and_(
                    Conversation.user_id == user_id,
                    Conversation.status == "active",
                )
            )
            .order_by(Conversation.session_start.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_or_create_session(
        self, user_id: str
    ) -> tuple[Conversation, bool]:
        conv = await self.get_active_for_user(user_id)
        if conv:
            return conv, False
        conv = await self.create({"user_id": user_id, "status": "active"})
        return conv, True

    async def close_session(self, conversation_id: str) -> None:
        await self.session.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(status="closed", session_end=datetime.now(timezone.utc))
        )

    async def increment_message_count(self, conversation_id: str) -> None:
        result = await self.session.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        conv = result.scalar_one_or_none()
        if conv:
            await self.session.execute(
                update(Conversation)
                .where(Conversation.id == conversation_id)
                .values(message_count=conv.message_count + 1)
            )


# ─────────────────────────────────────────────────────────────────────────────
# SynchronizationLog repository
# ─────────────────────────────────────────────────────────────────────────────
class SyncLogRepository(BaseRepository[SynchronizationLog]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(SynchronizationLog, session)

    async def get_latest(
        self, sync_type: Optional[str] = None
    ) -> Optional[SynchronizationLog]:
        q = select(SynchronizationLog)
        if sync_type:
            q = q.where(SynchronizationLog.sync_type == sync_type)
        q = q.order_by(SynchronizationLog.started_at.desc()).limit(1)
        result = await self.session.execute(q)
        return result.scalar_one_or_none()

    async def get_recent(self, limit: int = 10) -> Sequence[SynchronizationLog]:
        result = await self.session.execute(
            select(SynchronizationLog)
            .order_by(SynchronizationLog.started_at.desc())
            .limit(limit)
        )
        return result.scalars().all()

    async def start_sync(self, sync_type: str) -> SynchronizationLog:
        return await self.create({
            "sync_type": sync_type,
            "started_at": datetime.now(timezone.utc),
            "status": "running",
        })

    async def complete_sync(self, sync_id: str, **kwargs: Any) -> None:
        kwargs["completed_at"] = datetime.now(timezone.utc)
        kwargs.setdefault("status", "completed")
        await self.update(sync_id, kwargs)


# ─────────────────────────────────────────────────────────────────────────────
# AuditLog repository
# ─────────────────────────────────────────────────────────────────────────────
class AuditLogRepository(BaseRepository[AuditLog]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(AuditLog, session)

    async def log(
        self,
        action: str,
        entity_type: str,
        entity_id: Optional[str] = None,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
        performed_by: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> AuditLog:
        return await self.create({
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "old_values": old_values,
            "new_values": new_values,
            "performed_by": performed_by,
            "ip_address": ip_address,
        })
