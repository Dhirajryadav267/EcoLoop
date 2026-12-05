"""Test configuration.

Tests never touch the real Supabase database. They use:
- ``TEST_DATABASE_URL`` if set (a separate, disposable Supabase/PostgreSQL
  database — every table in it is dropped after the run), otherwise
- a throwaway SQLite file in a temp directory (test harness only; the
  application itself refuses SQLite outside ``ENVIRONMENT=test``).

Environment variables are set before the app is imported because the
engine is created from settings at import time.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="ecoloop-test-"))
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp / 'test.db'}"
# Make sure optional integrations are off unless a test turns them on.
for var in (
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "NVIDIA_API_KEY",
    "NVIDIA_MODEL",
    "OSRM_URL",
    "SUPABASE_URL",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_STORAGE_BUCKET",
    "VERCEL",
):
    os.environ[var] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from app.main import create_app  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def _schema() -> Iterator[None]:
    import app.models  # noqa: F401

    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean_tables() -> Iterator[None]:
    """Each test starts with empty tables (users, sessions, rate limits...)."""
    yield
    engine = get_engine()
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def db():  # type: ignore[no-untyped-def]
    from app.db.session import _session_factory

    with _session_factory()() as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(get_settings())) as c:
        yield c
