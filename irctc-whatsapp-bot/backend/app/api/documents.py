"""Document management API endpoints."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import structlog

from app.database.connection import get_db
from app.database.models import PackageDocument, ExtractionRecord
from app.database.schemas import PackageDocumentResponse, ExtractionRecordResponse
from app.security.authentication import require_admin

router = APIRouter(tags=["documents"])
logger = structlog.get_logger(__name__)


@router.get("/admin/documents", dependencies=[Depends(require_admin)])
async def list_documents(
    package_id: Optional[str] = None,
    extraction_status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    query = select(PackageDocument)
    if package_id:
        query = query.where(PackageDocument.package_id == package_id)
    if extraction_status:
        query = query.where(PackageDocument.extraction_status == extraction_status)

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0
    query = query.offset((page - 1) * page_size).limit(page_size).order_by(PackageDocument.created_at.desc())
    docs = (await db.execute(query)).scalars().all()

    return {
        "total": total,
        "page": page,
        "items": [PackageDocumentResponse.model_validate(d) for d in docs],
    }


@router.get("/admin/documents/{document_id}", dependencies=[Depends(require_admin)])
async def get_document(document_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(PackageDocument).where(PackageDocument.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    ex_records = (await db.execute(
        select(ExtractionRecord).where(ExtractionRecord.document_id == document_id)
    )).scalars().all()

    return {
        "document": PackageDocumentResponse.model_validate(doc),
        "extraction_records": [ExtractionRecordResponse.model_validate(r) for r in ex_records],
    }


@router.get("/admin/extraction-results", dependencies=[Depends(require_admin)])
async def extraction_results_summary(db: AsyncSession = Depends(get_db)):
    total = (await db.execute(select(func.count()).select_from(ExtractionRecord))).scalar() or 0
    completed = (await db.execute(
        select(func.count()).where(ExtractionRecord.status == "completed").select_from(ExtractionRecord)
    )).scalar() or 0
    failed = (await db.execute(
        select(func.count()).where(ExtractionRecord.status == "failed").select_from(ExtractionRecord)
    )).scalar() or 0

    recent = (await db.execute(
        select(ExtractionRecord).order_by(ExtractionRecord.created_at.desc()).limit(20)
    )).scalars().all()

    return {
        "total": total,
        "completed": completed,
        "failed": failed,
        "success_rate": round(completed / total * 100, 1) if total else 0,
        "recent": [ExtractionRecordResponse.model_validate(r) for r in recent],
    }
