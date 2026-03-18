"""Database table creation script for User Registry Service."""

import asyncio

from sqlalchemy import text

from shared.database.base import engine, init_db
from shared.utils.config import get_settings
from shared.utils.logging import get_logger, setup_logging

from .models import Base

logger = get_logger(__name__)


async def create_tables():
    """Create all database tables."""
    settings = get_settings()
    
    # Setup logging
    setup_logging(log_level="INFO")
    
    # Initialize database
    logger.info("Initializing database connection")
    init_db(settings.database_url, echo=True)
    
    # Create tables
    logger.info("Creating database tables")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    logger.info("Database tables created successfully")


if __name__ == "__main__":
    asyncio.run(create_tables())
