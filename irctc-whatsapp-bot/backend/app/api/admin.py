"""Admin management API endpoints."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import structlog

from app.database.connection import get_db
from app.database.models import Package, PackageDocument, SynchronizationLog, Conversation, ChatMessage
from app.security.authentication import require_admin

router = APIRouter(tags=["admin"])
logger = structlog.get_logger(__name__)

_sync_running = False
_last_sync: dict = {}


@router.get("/stats", dependencies=[Depends(require_admin)])
async def get_stats(db: AsyncSession = Depends(get_db)):
    total_packages = (await db.execute(select(func.count()).select_from(Package))).scalar() or 0
    active_packages = (await db.execute(select(func.count()).where(Package.status == "active").select_from(Package))).scalar() or 0
    total_docs = (await db.execute(select(func.count()).select_from(PackageDocument))).scalar() or 0
    verified_docs = (await db.execute(select(func.count()).where(PackageDocument.validation_status == "verified").select_from(PackageDocument))).scalar() or 0
    failed_docs = (await db.execute(select(func.count()).where(PackageDocument.extraction_status == "failed").select_from(PackageDocument))).scalar() or 0
    total_convs = (await db.execute(select(func.count()).select_from(Conversation))).scalar() or 0
    total_msgs = (await db.execute(select(func.count()).select_from(ChatMessage))).scalar() or 0

    return {
        "packages": {"total": total_packages, "active": active_packages, "inactive": total_packages - active_packages},
        "documents": {"total": total_docs, "verified": verified_docs, "extraction_failures": failed_docs},
        "conversations": {"total": total_convs, "total_messages": total_msgs},
        "sync": {"is_running": _sync_running, "last_sync": _last_sync},
    }


@router.post("/sync", dependencies=[Depends(require_admin)])
async def trigger_sync(background_tasks: BackgroundTasks):
    global _sync_running
    if _sync_running:
        raise HTTPException(status_code=409, detail="Sync already running")
    _sync_running = True
    background_tasks.add_task(_run_sync_task)
    return {"message": "Sync triggered", "status": "started", "timestamp": datetime.now(timezone.utc).isoformat()}


async def _run_sync_task():
    global _sync_running, _last_sync
    try:
        from app.synchronization.sync_service import SyncService
        service = SyncService()
        result = await service.full_sync()
        _last_sync = {"status": "completed", "timestamp": datetime.now(timezone.utc).isoformat(), "result": result}
    except Exception as e:
        logger.error("Sync task failed", error=str(e))
        _last_sync = {"status": "failed", "timestamp": datetime.now(timezone.utc).isoformat(), "error": str(e)}
    finally:
        _sync_running = False


@router.get("/sync/status", dependencies=[Depends(require_admin)])
async def sync_status(db: AsyncSession = Depends(get_db)):
    recent = (await db.execute(
        select(SynchronizationLog).order_by(SynchronizationLog.created_at.desc()).limit(10)
    )).scalars().all()
    return {
        "is_running": _sync_running,
        "last_sync": _last_sync,
        "history": [
            {
                "id": str(r.id),
                "sync_type": r.sync_type,
                "status": r.status,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "packages_discovered": r.packages_discovered,
                "packages_updated": r.packages_updated,
                "documents_downloaded": r.documents_downloaded,
                "extraction_failures": r.extraction_failures,
                "error_summary": r.error_summary,
            }
            for r in recent
        ],
    }


@router.post("/packages/{package_id}/reprocess", dependencies=[Depends(require_admin)])
async def reprocess_package(package_id: str, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Package).where(Package.id == package_id))
    pkg = result.scalar_one_or_none()
    if not pkg:
        raise HTTPException(status_code=404, detail="Package not found")
    background_tasks.add_task(_reprocess_package_task, package_id)
    return {"message": f"Reprocessing triggered for package {package_id}"}


async def _reprocess_package_task(package_id: str):
    logger.info("Reprocessing package", package_id=package_id)
    try:
        from app.synchronization.sync_service import SyncService
        service = SyncService()
        await service.partial_sync(package_id)
    except Exception as e:
        logger.error("Reprocess package failed", package_id=package_id, error=str(e))
