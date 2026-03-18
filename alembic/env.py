"""Alembic environment configuration.

Imports all service models so autogenerate can detect schema changes.
Supports DATABASE_URL override via environment variable.
"""

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from shared.database.base import Base  # noqa: E402

# Import all service models so Base.metadata includes their tables
import services.user_registry.models  # noqa: E402, F401
import services.verification.models  # noqa: E402, F401
import services.booking.models  # noqa: E402, F401
import services.payment.models  # noqa: E402, F401
import services.map.models  # noqa: E402, F401
import services.trip_manager.models  # noqa: E402, F401
import services.rating.models  # noqa: E402, F401
import services.dashcam.models  # noqa: E402, F401
import services.lost_item.models  # noqa: E402, F401
import services.ai_engine.models  # noqa: E402, F401
import services.emergency.models  # noqa: E402, F401
import services.compliance.models  # noqa: E402, F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Allow DATABASE_URL env var to override alembic.ini
database_url = os.environ.get("DATABASE_URL")
if database_url:
    # Alembic needs synchronous driver — swap asyncpg for psycopg2
    database_url = database_url.replace("+asyncpg", "+psycopg2")
    config.set_main_option("sqlalchemy.url", database_url)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    Generates SQL script without connecting to the database.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    Connects to the database and applies migrations directly.
    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
