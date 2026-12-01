"""
IRCTC Tourism WhatsApp Chatbot - Main FastAPI Application
"""
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import time

import sys, asyncio
if sys.platform.startswith('win'):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog

from app.config import get_settings
from app.database.connection import init_db, close_db
from app.monitoring.logger import configure_logging
from app.api.health import router as health_router
from app.api.packages import router as packages_router
from app.api.documents import router as documents_router
from app.api.admin import router as admin_router
from app.api.webhook import router as webhook_router

settings = get_settings()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    # Startup
    configure_logging(settings.log_level, settings.log_format)
    logger.info("Starting IRCTC Tourism Chatbot", env=settings.app_env, mock_mode=settings.mock_mode)
    try:
        await init_db()
        logger.info("Database initialized")
    except Exception as exc:
        if settings.mock_mode:
            logger.warning("Database unavailable during mock_mode startup; continuing", error=str(exc))
        else:
            raise
    yield
    # Shutdown
    await close_db()
    logger.info("Application shutdown complete")


app = FastAPI(
    title="IRCTC Tourism WhatsApp Chatbot API",
    description="AI-powered WhatsApp chatbot for IRCTC Tourism package information",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request timing middleware
@app.middleware("http")
async def add_request_timing(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(round(process_time * 1000, 2))
    return response


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception", path=str(request.url), error=str(exc), exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error", "path": str(request.url.path)},
    )


# Routers
app.include_router(health_router)
app.include_router(packages_router, prefix="/api")
app.include_router(documents_router, prefix="/api")
app.include_router(admin_router, prefix="/api/admin")
app.include_router(webhook_router)


@app.get("/", tags=["root"])
async def root():
    return {
        "app": settings.app_name,
        "version": "1.0.0",
        "env": settings.app_env,
        "mock_mode": settings.mock_mode,
        "docs": "/docs",
        "health": "/health",
    }
