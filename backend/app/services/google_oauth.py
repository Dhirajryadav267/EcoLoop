"""Google Sign-In: OAuth 2.0 authorization-code flow with PKCE.

1. ``start()`` builds Google's consent URL and a signed, short-lived cookie
   holding ``state``, ``nonce`` and the PKCE verifier (no server memory, so
   it works across serverless instances).
2. Google redirects to the callback; ``state`` must match the cookie.
3. ``exchange_code()`` trades the code for tokens (Authlib OAuth2 client).
4. ``verify_id_token()`` checks the ID token's signature against Google's
   published keys, plus issuer, audience, expiry and nonce.
5. ``sign_in()`` finds/links/creates the EcoLoop account. Identity comes only
   from the verified token, never from anything the browser sends.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

import jwt
from authlib.integrations.httpx_client import OAuth2Client
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import new_opaque_token, read_state, sign_state, utcnow
from app.models.enums import Role
from app.models.identity import OAuthAccount, Profile, User
from app.schemas.auth import normalise_email
from app.services import audit
from app.services.auth import (
    Client,
    IssuedSession,
    get_user_by_email,
    issue_session,
    load_user,
    revoke_all_sessions,
)

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("accounts.google.com", "https://accounts.google.com")
STATE_COOKIE = "ecoloop_oauth"

_jwks_client: jwt.PyJWKClient | None = None


class GoogleSignInError(Exception):
    """Carries a short code shown to the user on the login page."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Authorization:
    url: str
    state_cookie: str


def _client() -> OAuth2Client:
    s = get_settings()
    return OAuth2Client(
        client_id=s.GOOGLE_CLIENT_ID,
        client_secret=s.GOOGLE_CLIENT_SECRET.get_secret_value(),
        redirect_uri=s.GOOGLE_REDIRECT_URI,
        scope="openid email profile",
        code_challenge_method="S256",
        timeout=10,
    )


GOOGLE_OWNED_DOMAINS = {"gmail.com", "googlemail.com"}


def is_google_owned_address(email: str) -> bool:
    """Addresses whose domain Google itself owns (never transferable)."""
    return email.rsplit("@", 1)[-1].lower() in GOOGLE_OWNED_DOMAINS


def safe_next(path: str | None) -> str:
    """Only allow same-site relative paths as post-login destinations."""
    if path and path.startswith("/") and not path.startswith("//") and "\\" not in path:
        return path[:300]
    return "/dashboard"


def start(next_path: str | None) -> Authorization:
    state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), new_opaque_token()
    with _client() as client:
        url, _ = client.create_authorization_url(
            AUTHORIZE_URL, state=state, nonce=nonce, code_verifier=verifier, prompt="select_account"
        )
    cookie = sign_state({"state": state, "nonce": nonce, "verifier": verifier, "next": safe_next(next_path)})
    return Authorization(url=url, state_cookie=cookie)


def read_cookie(cookie: str | None, returned_state: str | None) -> dict[str, Any]:
    data = read_state(cookie) if cookie else None
    if not data or not returned_state or not secrets.compare_digest(str(data.get("state")), returned_state):
        raise GoogleSignInError("google_state")
    return data


def exchange_code(code: str, verifier: str) -> dict[str, Any]:
    try:
        with _client() as client:
            return dict(client.fetch_token(TOKEN_URL, code=code, code_verifier=verifier))
    except Exception as exc:  # noqa: BLE001 - network/provider errors
        raise GoogleSignInError("google_exchange") from exc


def _signing_key(id_token: str) -> Any:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient(JWKS_URL, cache_keys=True, lifespan=3600, timeout=10)
    return _jwks_client.get_signing_key_from_jwt(id_token).key


def verify_id_token(id_token: str, nonce: str) -> dict[str, Any]:
    try:
        claims = jwt.decode(
            id_token,
            _signing_key(id_token),
            algorithms=["RS256"],
            audience=get_settings().GOOGLE_CLIENT_ID,
            issuer=ISSUERS,
            options={"require": ["iss", "aud", "exp", "iat", "sub"]},
            leeway=30,
        )
    except Exception as exc:  # noqa: BLE001 - any validation failure
        raise GoogleSignInError("google_token") from exc
    if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise GoogleSignInError("google_token")
    if claims.get("email_verified") is not True or not claims.get("email"):
        raise GoogleSignInError("google_email_unverified")
    return claims


def sign_in(db: Session, claims: dict[str, Any], client: Client) -> IssuedSession:
    subject = str(claims["sub"])
    email = normalise_email(str(claims["email"]))
    now = utcnow()

    link = db.scalar(
        select(OAuthAccount).where(OAuthAccount.provider == "google", OAuthAccount.provider_subject == subject)
    )
    if link is not None:
        user = load_user(db, link.user_id)
        if user is None or not user.is_active:
            raise GoogleSignInError("account_disabled")
        link.last_login_at = now
        link.email = email
        audit.record(db, "auth.login", actor_id=user.id, entity_type="user", entity_id=user.id,
                     details={"method": "google"}, ip=client.ip)
        return issue_session(db, user, client)

    user = get_user_by_email(db, email)
    if user is not None and user.deleted_at is not None:
        if not user.deleted_by_self:
            raise GoogleSignInError("account_deleted")
        from app.services import accounts

        accounts.restore(db, user, user.id, client.ip)  # signing in cancels a self-requested deletion
    if user is not None:
        if not user.is_active:
            raise GoogleSignInError("account_disabled")
        is_admin = Role.ADMIN in user.role_set
        # Never hand a privileged account to whoever controls a Google account
        # with the same address: custom domains can change hands. Gmail is the
        # exception: Google owns the domain and addresses are never reissued,
        # so a verified Gmail identity proves control of the mailbox.
        if is_admin and not is_google_owned_address(email):
            raise GoogleSignInError("google_admin_blocked")
        # Admin accounts are created by a trusted workflow, so their password is
        # kept; for anyone else an unverified password may be a squatter's.
        if not is_admin and not user.email_verified and user.password_hash:
            # The existing password was set without proving the mailbox; the
            # verified Google owner wins and that password is discarded.
            user.password_hash = None
            revoke_all_sessions(db, user.id)
            audit.record(db, "auth.unverified_password_cleared", actor_id=user.id,
                         entity_type="user", entity_id=user.id, ip=client.ip)
        user.email_verified = True
        audit.record(db, "auth.google_linked", actor_id=user.id, entity_type="user", entity_id=user.id, ip=client.ip)
    else:
        user = User(email=email, email_verified=True)
        user.profile = Profile(full_name=str(claims.get("name") or "")[:200])
        db.add(user)
        db.flush()
        audit.record(db, "auth.registered", actor_id=user.id, entity_type="user", entity_id=user.id,
                     details={"method": "google"}, ip=client.ip)

    db.add(OAuthAccount(user_id=user.id, provider="google", provider_subject=subject,
                        email=email, last_login_at=now))
    db.flush()
    session = issue_session(db, user, client)
    session.user = load_user(db, user.id)  # type: ignore[assignment]
    return session
