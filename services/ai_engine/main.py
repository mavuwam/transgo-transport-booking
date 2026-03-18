"""AI Engine Service - Main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.database.base import init_db
from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .routers import predictions, recommendations, safety, pricing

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
    logger.info("AI Engine Service started", port=8010)
    yield
    logger.info("AI Engine Service shutting down")


app = FastAPI(
    title="AI Engine Service",
    description="AI/ML-powered predictions, recommendations, fraud detection, and optimization",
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

app.include_router(predictions.router, prefix="/ai", tags=["predictions"])
app.include_router(recommendations.router, prefix="/ai", tags=["recommendations"])
app.include_router(safety.router, prefix="/ai", tags=["safety"])
app.include_router(pricing.router, prefix="/ai", tags=["pricing"])


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "ai_engine"}


if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run("main:app", host="0.0.0.0", port=8010, reload=settings.debug)
