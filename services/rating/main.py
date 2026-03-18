"""Rating System Service - Main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.database.base import init_db
from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .routers import ratings, monitoring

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

    logger.info("Rating System Service started", port=8007)
    yield
    logger.info("Rating System Service shutting down")


app = FastAPI(
    title="Rating System Service",
    description="Manages quality ratings, reviews, and driver quality monitoring",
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

app.include_router(ratings.router, prefix="/ratings", tags=["ratings"])
app.include_router(monitoring.router, prefix="/monitoring", tags=["monitoring"])


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "rating"}


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8007,
        reload=settings.debug,
    )
