from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app


def test_liveness(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "ecoloop-api"
    assert body["environment"] == "test"


def test_readiness_reports_database_ok(client: TestClient) -> None:
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": {"status": "ok", "detail": None}}


def test_services_reports_optional_integrations_off(client: TestClient) -> None:
    body = client.get("/api/v1/health/services").json()
    assert body["configuration"]["status"] == "ok"
    assert body["database"]["status"] == "ok"
    for key in ("storage", "google_oauth", "nvidia_ai", "routing"):
        assert body[key]["status"] == "not_configured", key


def test_services_never_leaks_secret_values(fake_storage) -> None:  # type: ignore[no-untyped-def]
    secret = "nvapi-THIS-MUST-NOT-APPEAR"
    settings = Settings(
        ENVIRONMENT="test",
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="service-role-must-not-appear",
        SUPABASE_STORAGE_BUCKET="ecoloop",
        NVIDIA_API_KEY=secret,
        NVIDIA_MODEL="some/model",
        GOOGLE_CLIENT_ID="id.apps.googleusercontent.com",
        GOOGLE_CLIENT_SECRET="google-secret-value",
        GOOGLE_REDIRECT_URI="http://localhost:8000/api/v1/auth/google/callback",
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        res = c.get("/api/v1/health/services")
    assert res.status_code == 200
    body = res.json()
    assert body["nvidia_ai"]["status"] == "ok"
    assert body["google_oauth"]["status"] == "ok"
    assert body["storage"]["status"] == "ok"
    for leaked in (secret, "google-secret-value", "service-role-must-not-appear"):
        assert leaked not in res.text


def test_request_id_is_returned(client: TestClient) -> None:
    res = client.get("/api/v1/health", headers={"X-Request-ID": "abc123"})
    assert res.headers["X-Request-ID"] == "abc123"
    generated = client.get("/api/v1/health").headers["X-Request-ID"]
    assert len(generated) == 32


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    res = client.get("/api/v1/does-not-exist")
    assert res.status_code == 404
    error = res.json()["error"]
    assert error["code"] == "not_found"
    assert error["request_id"]


def test_openapi_docs_available(client: TestClient) -> None:
    assert client.get("/api/v1/openapi.json").status_code == 200
    assert client.get("/api/docs").status_code == 200
