"""Alembic migration environment.

Reads the database URL from app settings (DATABASE_URL), so no password is
ever written into alembic.ini.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool

# Importing the ORM models registers their tables on Base.metadata, so that
# `alembic revision --autogenerate` and `alembic check` can compare them with the database.
import app.adapters.orm  # noqa: F401
from app.adapters.db import Base, make_engine
from app.config import get_settings

config = context.config
# The test suite runs migrations too; it turns this off so Alembic does not
# replace pytest's logging set-up.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Write the SQL to stdout instead of running it (`alembic upgrade head --sql`)."""
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # make_engine sets a connect timeout: without one psycopg waits for ever
    # when no database is listening.
    engine = make_engine(get_settings().database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
