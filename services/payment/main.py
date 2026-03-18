"""Payment Processor Service - Main application."""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from shared.database.base import init_db
from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .payment_utils import DEFAULT_EXCHANGE_RATES, exchange_rate_cache
from .routers import currency, history, payments

logger = get_logger(__name__)

# Background task handle
_rate_refresh_task = None


async def refresh_exchange_rates():
    """Background task to refresh exchange rates every 60 minutes (Requirement 3.4)."""
    while True:
        try:
            # In production, this would call an external API
            # For now, use default rates as the data source
            exchange_rate_cache.update(DEFAULT_EXCHANGE_RATES)
            logger.info("Exchange rates refreshed")
        except Exception as e:
            # Fallback: keep last known rates (Requirement 3.4)
            logger.error("Failed to refresh exchange rates, using cached rates", error=str(e))
        await asyncio.sleep(3600)  # 60 minutes


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager."""
    global _rate_refresh_task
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

    # Initialize exchange rate cache with defaults
    exchange_rate_cache.update(DEFAULT_EXCHANGE_RATES)

    # Start background rate refresh task
    _rate_refresh_task = asyncio.create_task(refresh_exchange_rates())

    logger.info("Payment Processor Service started", port=8004)
    yield

    # Cancel background task
    if _rate_refresh_task:
        _rate_refresh_task.cancel()
        try:
            await _rate_refresh_task
        except asyncio.CancelledError:
            pass

    logger.info("Payment Processor Service shutting down")


app = FastAPI(
    title="Payment Processor Service",
    description="Handles multi-currency payment processing, exchange rates, and transaction history",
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

app.include_router(currency.router, prefix="/payments", tags=["currency"])
app.include_router(payments.router, prefix="/payments", tags=["payments"])
app.include_router(history.router, prefix="/payments", tags=["history"])


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "payment-processor",
        "exchange_rates_fresh": exchange_rate_cache.is_fresh,
    }


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8004,
        reload=settings.debug,
    )
