"""Google Sign-In end to end, with Google's endpoints replaced by a local
RSA key pair. The real signature, issuer, audience, expiry, nonce and state
checks all run."""

from __future__ import annotations

import time
from collections.abc import Iterator
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.services import auth as auth_service
from app.services import google_oauth

CLIENT_ID = "test-client.apps.googleusercontent.com"
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict]:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://testserver/api/v1/auth/google/callback")
    get_settings.cache_clear()

    profile = {"sub": "google-sub-123", "email": "Meera@Example.org", "email_verified": True, "name": "Meera"}
    state: dict = {"profile": profile, "overrides": {}}

    def fake_exchange(code: str, verifier: str) -> dict:
        assert code == "auth-code" and verifier  # PKCE verifier from the cookie is used
        now = int(time.time())
        claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "iat": now, "exp": now + 300,
                  "nonce": state["nonce"], **state["profile"], **state["overrides"]}
        return {"id_token": jwt.encode(claims, _KEY, algorithm="RS256")}

    monkeypatch.setattr(google_oauth, "exchange_code", fake_exchange)
    monkeypatch.setattr(google_oauth, "_signing_key", lambda token: _KEY.public_key())
    yield state
    get_settings.cache_clear()


def _start(c: TestClient, state: dict) -> str:
    res = c.get("/api/v1/auth/google/login?next=/onboarding", follow_redirects=False)
    assert res.status_code == 302
    query = parse_qs(urlparse(res.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"] and query["client_id"] == [CLIENT_ID]
    state["nonce"] = query["nonce"][0]
    return query["state"][0]


def _callback(c: TestClient, state_value: str):  # type: ignore[no-untyped-def]
    return c.get(f"/api/v1/auth/google/callback?code=auth-code&state={state_value}", follow_redirects=False)


def test_new_google_user_is_created_without_roles(google: dict) -> None:
    with TestClient(create_app(get_settings())) as c:
        res = _callback(c, _start(c, google))
        assert res.status_code == 302
        assert res.headers["location"] == "/auth/callback?next=/onboarding"
        session = c.post("/api/v1/auth/refresh")
        user = session.json()["user"]
        assert user["email"] == "meera@example.org"
        assert user["google_linked"] and user["email_verified"] and not user["has_password"]
        assert user["roles"] == [] and user["onboarding_completed"] is False

        # Signing in again uses the stored link (matched by Google's subject id).
        c.cookies.clear()
        again = _callback(c, _start(c, google))
        assert again.headers["location"].startswith("/auth/callback")


def test_state_mismatch_is_rejected(google: dict) -> None:
    with TestClient(create_app(get_settings())) as c:
        _start(c, google)
        res = _callback(c, "forged-state")
        assert res.headers["location"] == "/login?error=google_state"
        assert c.post("/api/v1/auth/refresh").status_code == 401


def test_missing_state_cookie_is_rejected(google: dict) -> None:
    with TestClient(create_app(get_settings())) as c:
        state_value = _start(c, google)
        c.cookies.clear()
        assert _callback(c, state_value).headers["location"] == "/login?error=google_state"


@pytest.mark.parametrize(
    ("override", "error"),
    [
        ({"email_verified": False}, "google_email_unverified"),
        ({"aud": "someone-elses-client"}, "google_token"),
        ({"iss": "https://evil.example"}, "google_token"),
        ({"exp": int(time.time()) - 3600}, "google_token"),
        ({"nonce": "replayed-nonce"}, "google_token"),
    ],
)
def test_invalid_id_tokens_are_rejected(google: dict, override: dict, error: str) -> None:
    google["overrides"] = override
    with TestClient(create_app(get_settings())) as c:
        assert _callback(c, _start(c, google)).headers["location"] == f"/login?error={error}"


def test_google_cannot_take_over_admin_account(google: dict, db) -> None:  # type: ignore[no-untyped-def]
    auth_service.ensure_admin(db, "meera@example.org", "temporary-pass-1")
    with TestClient(create_app(get_settings())) as c:
        assert _callback(c, _start(c, google)).headers["location"] == "/login?error=google_admin_blocked"


def test_gmail_admin_can_link_google_and_keeps_password(google: dict, db) -> None:  # type: ignore[no-untyped-def]
    google["profile"] = {**google["profile"], "email": "Owner.Admin@gmail.com"}
    auth_service.ensure_admin(db, "owner.admin@gmail.com", "temporary-pass-1")
    with TestClient(create_app(get_settings())) as c:
        assert _callback(c, _start(c, google)).headers["location"].startswith("/auth/callback")
        me = c.post("/api/v1/auth/refresh").json()["user"]
        assert "admin" in me["roles"] and me["google_linked"] and me["has_password"]
        c.cookies.clear()
        # Password sign-in still works too.
        login = c.post("/api/v1/auth/login", json={"email": "owner.admin@gmail.com", "password": "temporary-pass-1"})
        assert login.status_code == 200


def test_unverified_password_account_is_secured_on_google_link(google: dict) -> None:
    with TestClient(create_app(get_settings())) as c:
        # Someone registered this address with a password, never proving the mailbox.
        c.post("/api/v1/auth/register",
               json={"email": "meera@example.org", "password": "squatter-pass-1", "full_name": "X"})
        c.cookies.clear()
        assert _callback(c, _start(c, google)).headers["location"].startswith("/auth/callback")
        # The real mailbox owner now holds the account; the squatter's password is gone.
        res = c.post("/api/v1/auth/login", json={"email": "meera@example.org", "password": "squatter-pass-1"})
        assert res.status_code == 401


def test_cancel_on_google_screen(google: dict) -> None:
    with TestClient(create_app(get_settings())) as c:
        res = c.get("/api/v1/auth/google/callback?error=access_denied", follow_redirects=False)
        assert res.headers["location"] == "/login?error=google_cancelled"


def test_google_unavailable_when_not_configured(client: TestClient) -> None:
    res = client.get("/api/v1/auth/google/login", follow_redirects=False)
    assert res.headers["location"] == "/login?error=google_unavailable"
    assert client.get("/api/v1/auth/providers").json()["google"] is False
