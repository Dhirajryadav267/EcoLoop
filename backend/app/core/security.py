"""Password hashing, token creation and signed short-lived state."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id with library-recommended parameters
# Verified when an email is unknown, so response time doesn't reveal whether
# an account exists.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

ACCESS_AUDIENCE = "ecoloop:access"
STATE_AUDIENCE = "ecoloop:oauth-state"
ALGORITHM = "HS256"


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


# --- Passwords ---------------------------------------------------------------
def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        # Unknown account or Google-only account: still spend the same time.
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and bool(password_hash)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


# --- Opaque tokens (refresh, password reset) ---------------------------------
def new_opaque_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# --- Access tokens (JWT) ----------------------------------------------------
def create_access_token(user_id: uuid.UUID) -> tuple[str, int]:
    settings = get_settings()
    lifetime = settings.ACCESS_TOKEN_MINUTES * 60
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "aud": ACCESS_AUDIENCE,
        "iat": now,
        "exp": now + timedelta(seconds=lifetime),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.signing_key, algorithm=ALGORITHM), lifetime


def decode_access_token(token: str) -> uuid.UUID | None:
    try:
        claims = jwt.decode(
            token,
            get_settings().signing_key,
            algorithms=[ALGORITHM],
            audience=ACCESS_AUDIENCE,
            options={"require": ["exp", "iat", "sub", "aud"]},
        )
        return uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError):
        return None


# --- Signed state for the OAuth round trip -----------------------------------
def sign_state(data: dict[str, Any], minutes: int = 10) -> str:
    now = utcnow()
    payload = {**data, "aud": STATE_AUDIENCE, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, get_settings().signing_key, algorithm=ALGORITHM)


def read_state(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(
            token, get_settings().signing_key, algorithms=[ALGORITHM], audience=STATE_AUDIENCE
        )
    except jwt.PyJWTError:
        return None
