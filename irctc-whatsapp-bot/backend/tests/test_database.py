"""Tests for database repositories (mocked async session)."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.database.models import (
    AuditLog,
    Conversation,
    Package,
    PackageDocument,
    SynchronizationLog,
    WhatsAppUser,
)
from app.database.repository import (
    AuditLogRepository,
    ConversationRepository,
    DocumentRepository,
    PackageRepository,
    SyncLogRepository,
    WhatsAppUserRepository,
)


def _make_mock_session() -> MagicMock:
    session = MagicMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.execute = AsyncMock()
    session.delete = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_package_repository_create_and_get_by_code():
    session = _make_mock_session()
    repo = PackageRepository(session)

    created = await repo.create({
        "package_code": "TEST-GOA-001",
        "name": "Goa Beach Tour",
        "category": "domestic",
        "destination": "Goa",
        "status": "active",
    })
    assert isinstance(created, Package)
    assert created.package_code == "TEST-GOA-001"
    assert created.name == "Goa Beach Tour"
    session.add.assert_called_once()
    session.flush.assert_awaited_once()

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = created
    session.execute.return_value = mock_result

    fetched = await repo.get_by_code("TEST-GOA-001")
    assert fetched is created


@pytest.mark.asyncio
async def test_document_repository_get_current_and_update_status():
    session = _make_mock_session()
    doc = PackageDocument(
        id="doc-1",
        package_id="pkg-1",
        filename="TEST-GOA-001_v1.pdf",
        sha256_hash="abc123",
        version_number=1,
        is_current=True,
        extraction_status="pending",
    )
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = doc
    session.execute.return_value = mock_result

    repo = DocumentRepository(session)
    current = await repo.get_current_version("pkg-1")
    assert current is doc

    await repo.update_extraction_status("doc-1", "completed")
    assert session.execute.await_count == 2


@pytest.mark.asyncio
async def test_whatsapp_user_get_or_create_existing():
    session = _make_mock_session()
    user = WhatsAppUser(
        id="u-1",
        phone_number="+919999999999",
        wa_id="919999999999",
        last_active_at=datetime.now(timezone.utc),
    )
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = user
    session.execute.return_value = mock_result

    repo = WhatsAppUserRepository(session)
    found, created_flag = await repo.get_or_create("+919999999999", "919999999999")
    assert found is user
    assert created_flag is False


@pytest.mark.asyncio
async def test_conversation_repository_session_and_increment():
    session = _make_mock_session()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    repo = ConversationRepository(session)
    conv, is_new = await repo.get_or_create_session("user-1")
    assert is_new is True
    assert isinstance(conv, Conversation)
    assert conv.user_id == "user-1"

    conv.message_count = 0
    mock_result.scalar_one_or_none.return_value = conv
    await repo.increment_message_count(conv.id)
    assert session.execute.await_count >= 2


@pytest.mark.asyncio
async def test_sync_log_and_audit_log_repositories():
    session = _make_mock_session()
    sync_repo = SyncLogRepository(session)
    log = await sync_repo.start_sync(sync_type="full")
    assert isinstance(log, SynchronizationLog)
    assert log.status == "running"

    audit_repo = AuditLogRepository(session)
    audit = await audit_repo.log(action="sync_started", entity_type="sync", entity_id=log.id)
    assert isinstance(audit, AuditLog)
    assert audit.action == "sync_started"
