"""Create database tables for Verification Service."""

import asyncio

from sqlalchemy.ext.asyncio import create_async_engine

from shared.database.base import Base
from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .models import VerificationDocumentDB, VerificationQueueDB, VerificationHistoryDB

logger = get_logger(__name__)


async def create_tables():
    """Create all database tables."""
    settings = get_settings()
    setup_logging(log_level="INFO")
    
    logger.info("Creating database tables for Verification Service")
    
    engine = create_async_engine(
        settings.database_url,
        echo=True,
    )
    
    async with engine.begin() as conn:
        # Import all models to ensure they're registered
        await conn.run_sync(Base.metadata.create_all)
    
    await engine.dispose()
    
    logger.info("Database tables created successfully")


if __name__ == "__main__":
    asyncio.run(create_tables())
