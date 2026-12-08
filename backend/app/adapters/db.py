"""SQLAlchemy 2.0 set-up shared by every ORM model, repository and migration.

The ORM models (Stage 1 ERD, Figure 13) live in `app.adapters.orm`, which
`migrations/env.py` imports so Alembic can compare them with the database.
"""

from typing import Any

from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# Fixed constraint names, so Alembic migrations stay the same on every machine.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Without a timeout psycopg waits for ever when no database is listening
# (seen on Windows when the PostgreSQL service is stopped).
CONNECT_TIMEOUT_SECONDS = 10


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def make_engine(url: str, **options: Any) -> Engine:
    """One engine per process. `pool_pre_ping` replaces connections the server has closed."""
    return create_engine(
        url,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
        pool_pre_ping=True,
        **options,
    )


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Sessions for one request each (build step 4 commits once at the end of a request).

    `expire_on_commit=False` keeps loaded values readable after the commit, so the
    API can still build its response from them.
    """
    return sessionmaker(engine, expire_on_commit=False)
