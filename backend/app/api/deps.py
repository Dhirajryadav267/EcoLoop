"""Authentication and authorization dependencies.

Every permission decision is made here or in services; the frontend only
hides controls for convenience.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.request_info import client_ip, user_agent
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.enums import Role
from app.models.identity import User
from app.services.auth import Client, load_user

_bearer = HTTPBearer(auto_error=False, description="Paste an access token (from POST /api/v1/auth/token or /auth/login).")
# Documents the email + password option in the docs' Authorize dialog. It reads the same
# Authorization header, so it never changes how requests are authenticated.
_password_flow = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False,
                                      description="Sign in with your EcoLoop email (as username) and password.")


def get_client(request: Request) -> Client:
    return Client(ip=client_ip(request), user_agent=user_agent(request))


def _authenticate(credentials: HTTPAuthorizationCredentials | None, db: Session) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(401, "not_authenticated", "Please sign in.")
    user_id = decode_access_token(credentials.credentials)
    user = load_user(db, user_id) if user_id else None
    if user is None:
        raise AppError(401, "not_authenticated", "Your session has expired. Please sign in again.")
    if user.deleted_at is not None:
        raise AppError(403, "account_deleted", "This account was deleted. Contact the EcoLoop team within 30 days of deletion to restore it.")
    if not user.is_active:
        raise AppError(403, "account_disabled", "This account has been disabled.")
    return user


def get_user_allowing_pending(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    _docs_password_flow: str | None = Depends(_password_flow),
    db: Session = Depends(get_db),
) -> User:
    """Signed-in user, even if they still must change a bootstrap password or
    finish onboarding. Only for /auth/me, password change and onboarding."""
    return _authenticate(credentials, db)


def get_current_user(user: User = Depends(get_user_allowing_pending)) -> User:
    if user.must_change_password:
        raise AppError(403, "password_change_required", "Please set a new password to continue.")
    return user


def get_onboarded_user(user: User = Depends(get_current_user)) -> User:
    if not user.onboarding_completed:
        raise AppError(403, "onboarding_required", "Please finish setting up your account.")
    return user


def require_roles(*roles: Role) -> Callable[[User], User]:
    """Dependency factory: the user must hold at least one of ``roles``."""

    def dependency(user: User = Depends(get_onboarded_user)) -> User:
        if not user.role_set & set(roles):
            raise AppError(403, "forbidden", "You don't have permission to do that.")
        return user

    return dependency
