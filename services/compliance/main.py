"""Compliance Monitor Service - Main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.database.base import init_db
from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .routers import data_protection, jurisdiction, driver_compliance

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
    init_db(settings.database_url, echo=settings.debug, pool_size=settings.db_pool_size, max_overflow=settings.db_max_overflow)
    logger.info("Compliance Monitor Service started", port=8012)
    yield
    logger.info("Compliance Monitor Service shutting down")


app = FastAPI(
    title="Compliance Monitor Service",
    description="Data protection, jurisdiction compliance, driver hours, insurance, and privacy management",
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

app.include_router(data_protection.router, prefix="/compliance", tags=["data-protection"])
app.include_router(jurisdiction.router, prefix="/compliance", tags=["jurisdiction"])
app.include_router(driver_compliance.router, prefix="/compliance", tags=["driver-compliance"])


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "compliance"}


if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run("main:app", host="0.0.0.0", port=8012, reload=settings.debug)
