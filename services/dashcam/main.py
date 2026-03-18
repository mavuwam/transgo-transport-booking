"""Dashcam Service - Main application.

Provides dashcam recording management, secure footage storage,
incident management, and privacy compliance. Runs on port 8008.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.database.base import init_db
from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .routers import sessions, footage, incidents

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager."""
    settings = get_settings()

    setup_logging(
        log_level="DEBUG" if settings.debug else "INFO",
        json_logs=settings.environment == "production",
    )

    logger.info("Initializing database connection")
    init_db(
        settings.database_url,
        echo=settings.debug,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )

    logger.info("Dashcam Service started", port=8008)
    yield
    logger.info("Dashcam Service shutting down")


app = FastAPI(
    title="Dashcam Service",
    description="Manages dashcam recording, footage storage, incident management, and privacy compliance",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(sessions.router, prefix="/dashcam", tags=["sessions"])
app.include_router(footage.router, prefix="/dashcam", tags=["footage"])
app.include_router(incidents.router, prefix="/dashcam", tags=["incidents"])


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "dashcam"}


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8008,
        reload=settings.debug,
    )
