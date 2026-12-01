"""
Database connection management using SQLAlchemy 2.0 async + psycopg3.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from sqlalchemy import text

from app.config import get_settings
from app.monitoring.logger import get_logger

logger = get_logger(__name__)

# Module-level singletons (populated by init_db)
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None
_redis_client: aioredis.Redis | None = None


def _build_engine(settings=None) -> AsyncEngine:
    if settings is None:
        settings = get_settings()
    return create_async_engine(
        settings.async_database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        echo=settings.db_echo,
        pool_pre_ping=True,
    )


async def init_db() -> None:
    """Initialize the async engine and session factory. Called on app startup."""
    global _engine, _session_factory, _redis_client
    settings = get_settings()

    logger.info("initializing_database", url=settings.async_database_url.split("@")[-1])
    _engine = _build_engine(settings)
    _session_factory = async_sessionmaker(
        bind=_engine,
        expire_on_commit=False,
        class_=AsyncSession,
    )

    # Verify connectivity
    async with _engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    logger.info("database_connected")

    # Redis
    _redis_client = aioredis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    await _redis_client.ping()
    logger.info("redis_connected", url=settings.redis_url)


async def close_db() -> None:
    """Dispose engine and close Redis on shutdown."""
    global _engine, _redis_client
    if _engine:
        await _engine.dispose()
        logger.info("database_disconnected")
    if _redis_client:
        await _redis_client.aclose()
        logger.info("redis_disconnected")


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yields an async DB session."""
    if _session_factory is None:
        raise RuntimeError("Database not initialised. Call init_db() first.")
    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_redis() -> aioredis.Redis:
    """FastAPI dependency: returns the shared Redis client."""
    if _redis_client is None:
        raise RuntimeError("Redis not initialised. Call init_db() first.")
    return _redis_client


@asynccontextmanager
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Context manager for use outside FastAPI (e.g. Celery tasks)."""
    if _session_factory is None:
        # Build engine on-the-fly for Celery workers
        settings = get_settings()
        engine = _build_engine(settings)
        factory = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()
        await engine.dispose()
    else:
        async with _session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()


async def check_db_health() -> dict:
    """Return DB health status dict."""
    if _engine is None:
        return {"status": "unavailable", "error": "Engine not initialized"}
    try:
        async with _engine.connect() as conn:
            result = await conn.execute(text("SELECT version()"))
            version = result.scalar()
        return {"status": "healthy", "version": version}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def check_redis_health() -> dict:
    """Return Redis health status dict."""
    if _redis_client is None:
        return {"status": "unavailable", "error": "Redis not initialized"}
    try:
        pong = await _redis_client.ping()
        info = await _redis_client.info("server")
        return {
            "status": "healthy" if pong else "unhealthy",
            "version": info.get("redis_version", "unknown"),
        }
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}
