"""Database session context manager."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import async_session_factory


class DatabaseSession:
    """Context manager for database sessions."""

    @staticmethod
    @asynccontextmanager
    async def get_session() -> AsyncGenerator[AsyncSession, None]:
        """Get a database session.

        Yields:
            AsyncSession: Database session
        """
        if not async_session_factory:
            raise RuntimeError(
                "Database not initialized. Call init_db() first."
            )

        async with async_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()
