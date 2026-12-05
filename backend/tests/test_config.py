from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app

PG = "postgresql://u:p@aws-0-region.pooler.supabase.com:6543/postgres"
STORAGE = {
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "service-role",
    "SUPABASE_STORAGE_BUCKET": "ecoloop",
}


@pytest.mark.parametrize("raw", [PG, PG.replace("postgresql://", "postgres://")])
def test_supabase_urls_use_psycopg_driver(raw: str) -> None:
    url = Settings(DATABASE_URL=raw).DATABASE_URL
    assert url == "postgresql+psycopg://u:p@aws-0-region.pooler.supabase.com:6543/postgres"


def test_cors_origins_accept_comma_separated_string() -> None:
    s = Settings(DATABASE_URL=PG, CORS_ORIGINS="http://a.test, http://b.test")
    assert s.CORS_ORIGINS == ["http://a.test", "http://b.test"]


def test_sqlite_is_rejected_outside_tests() -> None:
    for env in ("development", "production"):
        problems = Settings(ENVIRONMENT=env, DATABASE_URL="sqlite:///x.db").validate_for_runtime()
        assert any("Supabase PostgreSQL" in p for p in problems), env


def test_production_requires_secret_and_storage() -> None:
    joined = " ".join(
        Settings(ENVIRONMENT="production", DATABASE_URL=PG, SECRET_KEY="short").validate_for_runtime()
    )
    assert "SECRET_KEY" in joined
    assert "SUPABASE_STORAGE_BUCKET" in joined


def test_production_accepts_complete_configuration() -> None:
    s = Settings(ENVIRONMENT="production", DATABASE_URL=PG, SECRET_KEY="x" * 48, **STORAGE)
    assert s.validate_for_runtime() == []


def test_missing_database_url_is_reported() -> None:
    assert "DATABASE_URL is not set." in Settings(_env_file=None, DATABASE_URL="").validate_for_runtime()  # type: ignore[call-arg]


def test_misconfigured_app_starts_degraded_and_explains_why() -> None:
    settings = Settings(ENVIRONMENT="production", DATABASE_URL=PG, SECRET_KEY="short")
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        # Health stays reachable and names the missing settings (never values).
        services = c.get("/api/v1/health/services").json()
        assert services["configuration"]["status"] == "unavailable"
        assert "SECRET_KEY" in services["configuration"]["detail"]
        assert c.get("/api/v1/health").status_code == 200
        # Everything else is refused with a clear error.
        res = c.get("/api/v1/anything")
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "service_misconfigured"


def test_null_pool_is_automatic_on_vercel() -> None:
    assert Settings(DATABASE_URL=PG, VERCEL="1").use_null_pool
    assert not Settings(DATABASE_URL=PG, VERCEL="").use_null_pool
    assert Settings(DATABASE_URL=PG, DATABASE_POOL="null").use_null_pool


def test_optional_integrations_default_off(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("GOOGLE_CLIENT_ID", "NVIDIA_API_KEY", "SUPABASE_URL"):
        monkeypatch.delenv(var, raising=False)
    s = Settings(_env_file=None, DATABASE_URL=PG)  # type: ignore[call-arg]
    assert not s.google_oauth_configured
    assert not s.nvidia_configured
    assert not s.storage_configured
