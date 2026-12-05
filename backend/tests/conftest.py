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
    _seed_reference_data(engine)
    yield
    Base.metadata.drop_all(engine)


REFERENCE_TABLES = {"food_categories", "ewaste_categories"}  # seeded by migrations; kept between tests


def _seed_reference_data(engine) -> None:  # type: ignore[no-untyped-def]
    from app.models.catalog import LABELS
    from app.models.ewaste import EwasteCategoryRow
    from app.models.food import FoodCategoryRow

    with engine.begin() as conn:
        conn.execute(EwasteCategoryRow.__table__.insert(), [
            {"slug": slug, "label": label, "description": None, "is_active": True, "sort_order": i}
            for i, (slug, label) in enumerate(LABELS["ewaste_categories"].items())
        ])
        conn.execute(FoodCategoryRow.__table__.insert(), [
            {"slug": slug, "label": label, "is_active": True, "sort_order": i}
            for i, (slug, label) in enumerate(LABELS["food_categories"].items())
        ])


@pytest.fixture(autouse=True)
def _clean_tables() -> Iterator[None]:
    """Each test starts with empty tables (users, sessions, rate limits...)."""
    yield
    engine = get_engine()
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name not in REFERENCE_TABLES:
                conn.execute(table.delete())
        # Reference tables: drop rows a test added and undo edits.
        for table in REFERENCE_TABLES:
            conn.execute(Base.metadata.tables[table].delete())
    _seed_reference_data(engine)


@pytest.fixture
def db():  # type: ignore[no-untyped-def]
    from app.db.session import _session_factory

    with _session_factory()() as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(get_settings())) as c:
        yield c


class FakeStorage:
    """In-memory stand-in for Supabase Storage."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []
        self.public = False

    def create_signed_upload_url(self, key: str) -> str:
        return f"https://storage.test/upload/{key}?token=t"

    def put(self, key: str, data: bytes) -> None:
        self.objects[key] = data

    def download(self, key: str, max_bytes: int):  # type: ignore[no-untyped-def]
        return self.objects.get(key)

    def delete(self, keys: list[str]) -> None:
        for k in keys:
            self.objects.pop(k, None)
            self.deleted.append(k)

    def signed_download_url(self, key: str, expires_in: int = 3600) -> str:
        return f"https://storage.test/view/{key}"

    def signed_download_urls(self, keys: list[str], expires_in: int = 3600) -> dict[str, str]:
        return {k: f"https://storage.test/view/{k}" for k in keys}

    def bucket_info(self):  # type: ignore[no-untyped-def]
        from app.services.storage import BucketInfo

        return BucketInfo(public=self.public, file_size_limit=5242880, allowed_mime_types=None)


@pytest.fixture
def fake_storage(monkeypatch: pytest.MonkeyPatch) -> FakeStorage:
    from app.services import storage

    fake = FakeStorage()
    for name in ("create_signed_upload_url", "download", "delete", "signed_download_url", "signed_download_urls", "bucket_info"):
        monkeypatch.setattr(storage, name, getattr(fake, name))
    return fake
