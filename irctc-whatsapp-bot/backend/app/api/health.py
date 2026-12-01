"""Health check endpoint."""
from datetime import datetime, timezone
from fastapi import APIRouter
from fastapi.responses import JSONResponse
import structlog

from app.database.connection import check_db_health
from app.config import get_settings

router = APIRouter(tags=["health"])
logger = structlog.get_logger(__name__)
settings = get_settings()


@router.get("/health")
async def health_check():
    """Check application health including database and Redis."""
    db_ok = False
    redis_ok = False

    # Check DB
    try:
        db_status = await check_db_health()
        db_ok = db_status.get("status") == "healthy" if isinstance(db_status, dict) else bool(db_status)
    except Exception as e:
        logger.error("DB health check failed", error=str(e))

    # Check Redis
    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(settings.redis_url, socket_timeout=2)
        await r.ping()
        await r.aclose()
        redis_ok = True
    except Exception as e:
        logger.warning("Redis health check failed", error=str(e))

    overall = "healthy" if db_ok else "degraded"
    status_code = 200 if db_ok else 503

    return JSONResponse(
        status_code=status_code,
        content={
            "status": overall,
            "version": "1.0.0",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "mock_mode": settings.mock_mode,
            "services": {
                "database": "ok" if db_ok else "unavailable",
                "redis": "ok" if redis_ok else "unavailable",
                "crawler": "disabled" if not settings.crawler_enabled else "enabled",
                "whatsapp": "disabled" if not settings.whatsapp_enabled else "enabled",
            },
        },
    )
