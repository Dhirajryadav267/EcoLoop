from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.deps import require_roles
from app.core.config import get_settings
from app.main import create_app
from app.models.enums import Role
from app.models.identity import RefreshToken, User
from app.services import auth as auth_service
from tests.helpers import onboarding_payload

PASSWORD = "green-planet-42"


def register(client: TestClient, email: str = "Asha@Example.org", password: str = PASSWORD, name: str = "Asha Rao"):
    return client.post("/api/v1/auth/register", json={"email": email, "password": password, "full_name": name})


def bearer(res) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


# --- Registration & login -------------------------------------------------------
def test_register_creates_account_and_session(client: TestClient) -> None:
    res = register(client)
    assert res.status_code == 201
    body = res.json()
    assert body["user"]["email"] == "asha@example.org"  # normalised
    assert body["user"]["roles"] == []
    assert body["user"]["onboarding_completed"] is False
    assert body["user"]["profile"]["full_name"] == "Asha Rao"
    cookie = res.headers["set-cookie"]
    assert "ecoloop_refresh=" in cookie and "HttpOnly" in cookie and "Path=/api/v1/auth" in cookie

    me = client.get("/api/v1/auth/me", headers=bearer(res))
    assert me.status_code == 200 and me.json()["email"] == "asha@example.org"


def test_register_rejects_duplicate_email_case_insensitively(client: TestClient) -> None:
    assert register(client).status_code == 201
    res = register(client, email="ASHA@example.org")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize(
    ("password", "reason"),
    [("short1", "at least 8"), ("password123", "too common"), ("aaaaaaaaaa", "too common")],
)
def test_register_rejects_weak_passwords(client: TestClient, password: str, reason: str) -> None:
    res = register(client, password=password)
    assert res.status_code == 422
    assert reason in res.json()["error"]["message"]


def test_register_rejects_invalid_email(client: TestClient) -> None:
    res = register(client, email="not-an-email")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "validation_error"


def test_login_success_and_generic_failures(client: TestClient) -> None:
    register(client)
    assert client.post("/api/v1/auth/login", json={"email": "asha@example.org", "password": PASSWORD}).status_code == 200
    wrong = client.post("/api/v1/auth/login", json={"email": "asha@example.org", "password": "nope-nope-nope"})
    unknown = client.post("/api/v1/auth/login", json={"email": "nobody@example.org", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    # Same message either way: no hint about which emails have accounts.
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_me_requires_valid_token(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


# --- Sessions ----------------------------------------------------------------------
def test_refresh_rotates_token(client: TestClient) -> None:
    register(client)
    first = client.cookies.get("ecoloop_refresh")
    res = client.post("/api/v1/auth/refresh")
    assert res.status_code == 200
    assert client.cookies.get("ecoloop_refresh") not in (None, first)
    assert client.get("/api/v1/auth/me", headers=bearer(res)).status_code == 200


def test_replayed_refresh_token_revokes_whole_session_family(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    register(client)
    stolen = client.cookies.get("ecoloop_refresh")
    assert client.post("/api/v1/auth/refresh").status_code == 200
    current = client.cookies.get("ecoloop_refresh")
    # Move the rotation outside the concurrency grace window.
    for token in db.scalars(select(RefreshToken).where(RefreshToken.revoked_at.is_not(None))):
        token.revoked_at = token.revoked_at - timedelta(minutes=5)
    db.commit()

    client.cookies.clear()
    client.cookies.set("ecoloop_refresh", stolen, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    # The legitimate (newer) token is now dead too.
    client.cookies.clear()
    client.cookies.set("ecoloop_refresh", current, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_concurrent_refresh_within_grace_is_allowed(client: TestClient) -> None:
    register(client)
    token = client.cookies.get("ecoloop_refresh")
    assert client.post("/api/v1/auth/refresh").status_code == 200
    client.cookies.clear()
    client.cookies.set("ecoloop_refresh", token, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 200


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    register(client)
    token = client.cookies.get("ecoloop_refresh")
    assert client.post("/api/v1/auth/logout").status_code == 200
    client.cookies.set("ecoloop_refresh", token, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


# --- Onboarding, roles, profile ------------------------------------------------------
def test_onboarding_assigns_self_service_roles_once(client: TestClient) -> None:
    headers = bearer(register(client))
    res = client.post("/api/v1/auth/onboarding", json=onboarding_payload(["food_donor", "citizen"]), headers=headers)
    assert res.status_code == 200
    assert res.json()["roles"] == ["citizen", "food_donor"]
    assert res.json()["onboarding_completed"] is True
    again = client.post("/api/v1/auth/onboarding", json=onboarding_payload(["citizen"]), headers=headers)
    assert again.status_code == 409


def test_onboarding_cannot_grant_admin(client: TestClient) -> None:
    headers = bearer(register(client))
    res = client.post("/api/v1/auth/onboarding", json=onboarding_payload(["admin"]), headers=headers)
    assert res.status_code == 422
    assert client.get("/api/v1/auth/me", headers=headers).json()["roles"] == []


def test_require_roles_enforced_on_backend() -> None:
    app = create_app(get_settings())
    probe = APIRouter()

    @probe.get("/api/v1/_admin_probe")
    def _probe(user: User = Depends(require_roles(Role.ADMIN))) -> dict[str, str]:
        return {"ok": user.email}

    app.include_router(probe)
    with TestClient(app) as c:
        headers = bearer(register(c))
        assert c.get("/api/v1/_admin_probe").status_code == 401
        assert c.get("/api/v1/_admin_probe", headers=headers).json()["error"]["code"] == "onboarding_required"
        c.post("/api/v1/auth/onboarding", json=onboarding_payload(["citizen"]), headers=headers)
        assert c.get("/api/v1/_admin_probe", headers=headers).status_code == 403


def test_profile_update_changes_only_own_profile(client: TestClient) -> None:
    other = bearer(register(client, email="other@example.org"))
    headers = bearer(register(client))
    res = client.patch("/api/v1/profiles/me", headers=headers,
                       json={"city": "  Pune ", "country": "in", "latitude": 18.52, "longitude": 73.85})
    assert res.status_code == 200
    profile = res.json()["profile"]
    assert (profile["city"], profile["country"], profile["latitude"]) == ("Pune", "IN", 18.52)
    assert client.get("/api/v1/auth/me", headers=other).json()["profile"]["city"] is None


def test_profile_rejects_half_coordinates(client: TestClient) -> None:
    headers = bearer(register(client))
    res = client.patch("/api/v1/profiles/me", headers=headers, json={"latitude": 10})
    assert res.status_code == 422


# --- Passwords -------------------------------------------------------------------------
def test_password_reset_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import notifications

    monkeypatch.setenv("SMTP_HOST", "smtp.example.org")
    monkeypatch.setenv("SMTP_FROM", "EcoLoop <noreply@example.org>")
    get_settings.cache_clear()
    sent: list[str] = []
    monkeypatch.setattr(notifications, "send_email", lambda to, subject, body: sent.append(body) or True)
    with TestClient(create_app(get_settings())) as client:
        _password_reset_flow(client, sent)
    get_settings.cache_clear()


def _password_reset_flow(client: TestClient, sent: list[str]) -> None:
    old_session = register(client)
    sent.clear()  # drop the registration confirmation email

    res = client.post("/api/v1/auth/password/forgot", json={"email": "asha@example.org"})
    assert res.status_code == 202
    token = sent[0].split("token=")[1].split()[0]

    reset = client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "fresh-start-99"})
    assert reset.status_code == 200
    # Existing sessions are ended and the link is single-use.
    client.cookies.set("ecoloop_refresh", old_session.cookies.get("ecoloop_refresh") or "", path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert client.post("/api/v1/auth/password/reset",
                       json={"token": token, "new_password": "another-one-77"}).status_code == 400
    login = client.post("/api/v1/auth/login", json={"email": "asha@example.org", "password": "fresh-start-99"})
    assert login.status_code == 200
    assert login.json()["user"]["email_verified"] is True


def test_forgot_password_does_not_reveal_unknown_emails(client: TestClient) -> None:
    register(client)
    known = client.post("/api/v1/auth/password/forgot", json={"email": "asha@example.org"})
    unknown = client.post("/api/v1/auth/password/forgot", json={"email": "ghost@example.org"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()


def test_change_password_requires_current_password(client: TestClient) -> None:
    headers = bearer(register(client))
    bad = client.post("/api/v1/auth/password/change", headers=headers,
                      json={"current_password": "wrong-pass-1", "new_password": "brand-new-123"})
    assert bad.status_code == 400
    ok = client.post("/api/v1/auth/password/change", headers=headers,
                     json={"current_password": PASSWORD, "new_password": "brand-new-123"})
    assert ok.status_code == 200


def test_login_is_rate_limited_per_email(client: TestClient) -> None:
    register(client)
    codes = [
        client.post("/api/v1/auth/login", json={"email": "asha@example.org", "password": "wrong-pass-1"}).status_code
        for _ in range(11)
    ]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429


# --- Admin bootstrap ----------------------------------------------------------------------
def test_bootstrap_admin_must_change_password_first(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    assert auth_service.ensure_admin(db, "admin@example.org", "temporary-pass-1") == "created"
    login = client.post("/api/v1/auth/login", json={"email": "admin@example.org", "password": "temporary-pass-1"})
    assert login.status_code == 200
    headers = bearer(login)
    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["roles"] == ["admin"] and me["must_change_password"] is True

    blocked = client.patch("/api/v1/profiles/me", headers=headers, json={"city": "Pune"})
    assert blocked.json()["error"]["code"] == "password_change_required"

    changed = client.post("/api/v1/auth/password/change", headers=headers,
                          json={"current_password": "temporary-pass-1", "new_password": "my-own-secret-9"})
    assert changed.status_code == 200
    assert client.patch("/api/v1/profiles/me", headers=headers, json={"city": "Pune"}).status_code == 200


def test_grant_admin_to_existing_account_keeps_password(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    register(client)
    assert auth_service.ensure_admin(db, "asha@example.org", None) == "updated"
    login = client.post("/api/v1/auth/login", json={"email": "asha@example.org", "password": PASSWORD})
    assert "admin" in login.json()["user"]["roles"]
    assert login.json()["user"]["must_change_password"] is False


def test_bootstrap_without_password_for_new_account_fails(db) -> None:  # type: ignore[no-untyped-def]
    from app.core.errors import AppError

    with pytest.raises(AppError):
        auth_service.ensure_admin(db, "new-admin@example.org", None)
    assert db.scalar(select(User).where(User.email == "new-admin@example.org")) is None


def test_api_token_with_email_and_password(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json={"email": "api@example.org", "password": "green-planet-42", "full_name": "Api"})
    client.cookies.clear()
    res = client.post("/api/v1/auth/token", data={"username": " API@example.org ", "password": "green-planet-42"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["token_type"] == "bearer" and body["expires_in"] > 0
    assert "set-cookie" not in res.headers  # no browser session is created
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == "api@example.org"

    bad = client.post("/api/v1/auth/token", data={"username": "api@example.org", "password": "wrong-password-1"})
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "invalid_credentials"


def test_docs_offer_bearer_and_password_sign_in(client: TestClient) -> None:
    schemes = client.get("/api/v1/openapi.json").json()["components"]["securitySchemes"]
    kinds = {v["type"] for v in schemes.values()}
    assert kinds == {"http", "oauth2"}
    flow = next(v for v in schemes.values() if v["type"] == "oauth2")["flows"]["password"]
    assert flow["tokenUrl"] == "/api/v1/auth/token"
