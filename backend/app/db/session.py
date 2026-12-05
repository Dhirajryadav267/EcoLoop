"""Database engine and session management.

The engine is created lazily on first use, so the app can start (and report
what is missing on its health endpoints) even when DATABASE_URL is not set.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, NullPool, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.errors import AppError


def build_engine(url: str, echo: bool = False, null_pool: bool = False) -> Engine:
    connect_args: dict[str, object] = {}
    kwargs: dict[str, object] = {"echo": echo}
    if null_pool:
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_pre_ping"] = True

    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    elif url.startswith("postgresql+psycopg"):
        # Supabase's transaction pooler (port 6543) does not support
        # server-side prepared statements; disabling them is harmless elsewhere.
        connect_args["prepare_threshold"] = None

    engine = create_engine(url, connect_args=connect_args, **kwargs)

    if url.startswith("sqlite"):
        # SQLite ignores foreign keys unless asked per connection.
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fk(dbapi_conn, _record):  # type: ignore[no-untyped-def]
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    if not settings.DATABASE_URL:
        raise AppError(503, "database_not_configured", "The database is not configured.")
    return build_engine(settings.DATABASE_URL, settings.DATABASE_ECHO, settings.use_null_pool)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a session that is always closed."""
    db = _session_factory()()
    try:
        yield db
    finally:
        db.close()
