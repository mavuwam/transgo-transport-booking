"""Trip Manager Service - Main application (port 8006)."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, select, func

from shared.database.base import init_db, get_db, async_session_factory
from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .models import TripRecordDB
from .routers import analytics, export, trips

logger = get_logger(__name__)

RETENTION_YEARS = 7
_retention_task = None


async def enforce_retention_policy():
    """Background job: delete trips older than 7 years unless on legal hold (Requirement 7.5)."""
    while True:
        try:
            if async_session_factory:
                async with async_session_factory() as session:
                    cutoff = datetime.utcnow() - timedelta(days=RETENTION_YEARS * 365)
                    # Count eligible records
                    count_q = (
                        select(func.count())
                        .select_from(TripRecordDB)
                        .where(
                            TripRecordDB.retention_expires_at <= datetime.utcnow(),
                            TripRecordDB.legal_hold == False,
                        )
                    )
                    result = await session.execute(count_q)
                    eligible = result.scalar() or 0

                    if eligible > 0:
                        await session.execute(
                            delete(TripRecordDB).where(
                                TripRecordDB.retention_expires_at <= datetime.utcnow(),
                                TripRecordDB.legal_hold == False,
                            )
                        )
                        await session.commit()
                        logger.info("Retention policy enforced", deleted=eligible)
        except Exception as e:
            logger.error("Retention policy job failed", error=str(e))

        await asyncio.sleep(86400)  # Run daily


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager."""
    global _retention_task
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

    # Start retention policy background job
    _retention_task = asyncio.create_task(enforce_retention_policy())

    logger.info("Trip Manager Service started", port=8006)
    yield

    if _retention_task:
        _retention_task.cancel()
        try:
            await _retention_task
        except asyncio.CancelledError:
            pass

    logger.info("Trip Manager Service shutting down")


app = FastAPI(
    title="Trip Manager Service",
    description="Records completed trips, provides history, export, and spending analytics",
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

app.include_router(trips.router, prefix="/trips", tags=["trips"])
app.include_router(export.router, prefix="/trips", tags=["export"])
app.include_router(analytics.router, prefix="/trips", tags=["analytics"])


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "trip-manager",
    }


@app.post("/trips/legal-hold", status_code=200)
async def set_legal_hold(trip_id: str, reason: str):
    """Set legal hold on a trip to prevent retention deletion (Requirement 7.5, 10.2)."""
    from sqlalchemy import update
    from shared.database.base import get_db as _get_db

    if not async_session_factory:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="Database not initialized")

    async with async_session_factory() as session:
        result = await session.execute(
            select(TripRecordDB).where(TripRecordDB.id == trip_id)
        )
        trip = result.scalar_one_or_none()
        if not trip:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Trip not found")

        trip.legal_hold = True
        await session.commit()
        logger.info("Legal hold set", trip_id=trip_id, reason=reason)
        return {"trip_id": trip_id, "legal_hold": True, "reason": reason}


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8006,
        reload=settings.debug,
    )
