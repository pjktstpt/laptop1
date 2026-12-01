"""Package API endpoints."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, func
from sqlalchemy.orm import selectinload
import structlog

from app.database.connection import get_db
from app.database.models import Package
from app.database.schemas import PackageResponse, PackageDetailResponse

router = APIRouter(tags=["packages"])
logger = structlog.get_logger(__name__)


@router.get("/packages", response_model=dict)
async def list_packages(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category: Optional[str] = None,
    status: Optional[str] = "active",
    db: AsyncSession = Depends(get_db),
):
    """List all packages with pagination."""
    query = select(Package)
    if status:
        query = query.where(Package.status == status)
    if category:
        query = query.where(Package.category == category)

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    query = query.offset((page - 1) * page_size).limit(page_size).order_by(Package.name)
    packages = (await db.execute(query)).scalars().all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
        "items": [PackageResponse.model_validate(p) for p in packages],
    }


@router.get("/packages/search", response_model=dict)
async def search_packages(
    q: Optional[str] = None,
    category: Optional[str] = None,
    destination: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Search packages by name, code, category or destination."""
    query = select(Package).where(Package.status == "active")
    if q:
        query = query.where(
            or_(
                Package.name.ilike(f"%{q}%"),
                Package.package_code.ilike(f"%{q}%"),
                Package.description.ilike(f"%{q}%"),
            )
        )
    if category:
        query = query.where(Package.category == category)
    if destination:
        query = query.where(Package.destination.ilike(f"%{destination}%"))

    packages = (await db.execute(query.limit(50))).scalars().all()
    return {"items": [PackageResponse.model_validate(p) for p in packages], "total": len(packages)}


@router.get("/packages/{package_id}", response_model=PackageDetailResponse)
async def get_package(package_id: str, db: AsyncSession = Depends(get_db)):
    """Get full package details."""
    result = await db.execute(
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
        .where(or_(Package.id == package_id, Package.package_code == package_id))
    )
    package = result.scalar_one_or_none()
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")
    return PackageDetailResponse.model_validate(package)
