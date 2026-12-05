"""Database-backed fixed-window rate limiting.

Serverless instances share no memory, so counters live in PostgreSQL. Each
hit is a single atomic upsert committed immediately, so it counts even when
the request later fails (e.g. a wrong password).
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import utcnow
from app.models.auth_support import RateLimitBucket


def hit(db: Session, key: str, limit: int, window_seconds: int) -> None:
    now = utcnow()
    cutoff = now - timedelta(seconds=window_seconds)
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    expired = RateLimitBucket.window_start < cutoff
    stmt = (
        insert(RateLimitBucket)
        .values(key=key[:255], window_start=now, count=1)
        .on_conflict_do_update(
            index_elements=[RateLimitBucket.key],
            set_={
                "count": case((expired, 1), else_=RateLimitBucket.count + 1),
                "window_start": case((expired, now), else_=RateLimitBucket.window_start),
            },
        )
        .returning(RateLimitBucket.count)
    )
    count = db.execute(stmt).scalar_one()
    db.commit()
    if count > limit:
        raise AppError(429, "rate_limited", "Too many attempts. Please wait a few minutes and try again.")
