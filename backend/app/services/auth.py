"""Account and session business rules."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    as_utc,
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    password_needs_rehash,
    utcnow,
    verify_password,
)
from app.models.auth_support import EmailVerificationToken, PasswordResetToken
from app.models.enums import Role
from app.models.identity import Profile, RefreshToken, User, UserRole
from app.schemas.auth import MeResponse, ProfileOut
from app.services import audit
from app.services.passwords import password_problem
from app.services.serializers import organization_out, volunteer_out

logger = logging.getLogger(__name__)

# A refresh token rotated within this many seconds may be presented again
# (two browser tabs refreshing at once) without being treated as theft.
REUSE_GRACE_SECONDS = 30


@dataclass
class IssuedSession:
    user: User
    access_token: str
    expires_in: int
    refresh_token: str


@dataclass
class Client:
    ip: str | None
    user_agent: str | None


def _invalid_session() -> AppError:
    return AppError(401, "invalid_session", "Your session has expired. Please sign in again.")


_USER_LOADS = (
    selectinload(User.roles),
    selectinload(User.profile),
    selectinload(User.oauth_accounts),
    selectinload(User.organizations),
    selectinload(User.volunteer_profile),
)


def load_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.scalar(
        select(User)
        .where(User.id == user_id)
        .options(*_USER_LOADS)
    )


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(
        select(User)
        .where(User.email == email)
        .options(*_USER_LOADS)
    )


def to_me(user: User) -> MeResponse:
    p = user.profile
    return MeResponse(
        id=user.id,
        email=user.email,
        email_verified=user.email_verified,
        roles=sorted(user.role_set),
        onboarding_completed=user.onboarding_completed,
        must_change_password=user.must_change_password,
        has_password=user.password_hash is not None,
        google_linked=any(a.provider == "google" for a in user.oauth_accounts),
        created_at=user.created_at,
        profile=ProfileOut(
            full_name=p.full_name,
            phone=p.phone,
            address_line=p.address_line,
            city=p.city,
            region=p.region,
            postal_code=p.postal_code,
            country=p.country,
            latitude=p.latitude,
            longitude=p.longitude,
        )
        if p
        else None,
        organizations=[organization_out(o) for o in user.organizations],
        volunteer=volunteer_out(user.volunteer_profile),
    )


def _check_password(password: str, email: str) -> None:
    problem = password_problem(password, email)
    if problem:
        raise AppError(422, "weak_password", problem)


# --- Sessions -----------------------------------------------------------------
def issue_session(
    db: Session, user: User, client: Client, family_id: uuid.UUID | None = None
) -> IssuedSession:
    """Create a refresh token (stored hashed) and an access token. Commits."""
    settings = get_settings()
    raw = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            family_id=family_id or uuid.uuid4(),
            expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_DAYS),
            user_agent=client.user_agent,
            ip_address=client.ip,
        )
    )
    user.last_login_at = utcnow() if family_id is None else user.last_login_at
    db.commit()
    access, lifetime = create_access_token(user.id)
    return IssuedSession(user=user, access_token=access, expires_in=lifetime, refresh_token=raw)


def refresh_session(db: Session, raw: str | None, client: Client) -> IssuedSession:
    if not raw:
        raise _invalid_session()
    now = utcnow()
    token = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)).with_for_update()
    )
    if token is None:
        raise _invalid_session()

    if token.revoked_at is not None:
        if token.replaced_by_id is not None and now - as_utc(token.revoked_at) < timedelta(
            seconds=REUSE_GRACE_SECONDS
        ):
            pass  # concurrent refresh from another tab: allowed, issue a sibling below
        else:
            # A rotated token was replayed: assume theft and end the whole chain.
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == token.family_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            audit.record(
                db, "auth.refresh_reuse_detected", actor_id=token.user_id,
                entity_type="refresh_token_family", entity_id=token.family_id, ip=client.ip,
            )
            db.commit()
            logger.warning("Refresh token reuse detected", extra={"user_id": str(token.user_id)})
            raise _invalid_session()

    if as_utc(token.expires_at) <= now:
        raise _invalid_session()
    user = load_user(db, token.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise _invalid_session()

    session = issue_session(db, user, client, family_id=token.family_id)
    if token.revoked_at is None:
        token.revoked_at = now
        token.replaced_by_id = db.scalar(
            select(RefreshToken.id).where(RefreshToken.token_hash == hash_token(session.refresh_token))
        )
        db.commit()
    return session


def revoke_refresh_token(db: Session, raw: str | None) -> None:
    if not raw:
        return
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()


def revoke_all_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


# --- Email & password ----------------------------------------------------------
def register(db: Session, email: str, password: str, full_name: str, client: Client) -> IssuedSession:
    _check_password(password, email)
    existing = get_user_by_email(db, email)
    if existing is not None:
        if existing.deleted_at is not None:
            raise AppError(409, "email_taken", "An account with this email was recently deleted. Sign in to restore it, or contact the EcoLoop team.")
        raise AppError(409, "email_taken", "An account with this email already exists. Try signing in.")
    user = User(email=email, password_hash=hash_password(password))
    user.profile = Profile(full_name=full_name)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # concurrent registration with the same email
        db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists. Try signing in.")
    audit.record(db, "auth.registered", actor_id=user.id, entity_type="user", entity_id=user.id,
                 details={"method": "password"}, ip=client.ip)
    send_verification_email(db, user)
    session = issue_session(db, user, client)
    session.user = load_user(db, user.id)  # type: ignore[assignment]  # fresh, with relationships
    return session


def login(db: Session, email: str, password: str, client: Client) -> IssuedSession:
    return issue_session(db, authenticate_password(db, email, password, client, method="password"), client)


def issue_api_token(db: Session, email: str, password: str, client: Client) -> tuple[str, int]:
    """Access token only (no refresh cookie or session), for API clients and the docs."""
    user = authenticate_password(db, email, password, client, method="api_token")
    db.commit()
    return create_access_token(user.id)


def authenticate_password(db: Session, email: str, password: str, client: Client, *, method: str) -> User:
    user = get_user_by_email(db, email)
    if user is None or not verify_password(password, user.password_hash):
        if user is not None:
            audit.record(db, "auth.login_failed", actor_id=user.id, entity_type="user",
                         entity_id=user.id, ip=client.ip)
            db.commit()
        raise AppError(401, "invalid_credentials", "Incorrect email or password.")
    if user.deleted_at is not None:
        # Signing in within the window cancels a deletion the user asked for.
        from app.services import accounts

        if not user.deleted_by_self:
            raise AppError(403, "account_deleted", "This account was deleted. Contact the EcoLoop team within 30 days of deletion to restore it.")
        accounts.restore(db, user, user.id, client.ip)
    if not user.is_active:
        raise AppError(403, "account_disabled", "This account has been disabled.")
    if password_needs_rehash(user.password_hash):  # type: ignore[arg-type]
        user.password_hash = hash_password(password)
    audit.record(db, "auth.login", actor_id=user.id, entity_type="user", entity_id=user.id,
                 details={"method": method}, ip=client.ip)
    return user


def change_password(db: Session, user: User, current: str | None, new: str, client: Client) -> None:
    if user.password_hash and not verify_password(current or "", user.password_hash):
        raise AppError(400, "wrong_password", "Your current password is incorrect.")
    if user.password_hash and verify_password(new, user.password_hash):
        raise AppError(422, "weak_password", "Choose a password different from your current one.")
    _check_password(new, user.email)
    user.password_hash = hash_password(new)
    user.must_change_password = False
    from app.services.notifications import notify

    notify(db, [user.id], "account.password_changed", "Your password was changed",
           "If this wasn't you, reset your password straight away.", "/account", email=True)
    audit.record(db, "auth.password_changed", actor_id=user.id, entity_type="user", entity_id=user.id, ip=client.ip)
    db.commit()


def request_password_reset(db: Session, email: str, client: Client) -> None:
    """Always succeeds from the caller's point of view (no account enumeration)."""
    settings = get_settings()
    user = get_user_by_email(db, email)
    if user is None or not user.is_active or user.deleted_at is not None:
        return
    now = utcnow()
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw = new_opaque_token()
    db.add(PasswordResetToken(
        user_id=user.id, token_hash=hash_token(raw),
        expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_MINUTES),
    ))
    audit.record(db, "auth.password_reset_requested", actor_id=user.id, entity_type="user",
                 entity_id=user.id, ip=client.ip)
    db.commit()

    link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw}"
    if settings.smtp_configured:
        from app.services.notifications import queue_email

        queue_email(
            user.email,
            "Reset your EcoLoop password",
            f"Someone asked to reset the password for your EcoLoop account.\n\n"
            f"Open this link within {settings.PASSWORD_RESET_MINUTES} minutes to choose a new password:\n{link}\n\n"
            "If this wasn't you, you can ignore this email.",
        )
    elif settings.is_production:
        logger.warning("Password reset requested but email is not configured; no link was sent.")
    else:
        logger.info("Password reset link (email not configured)", extra={"link": link})


def reset_password(db: Session, raw: str, new: str, client: Client) -> None:
    now = utcnow()
    token = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(raw)).with_for_update()
    )
    if token is None or token.used_at is not None or as_utc(token.expires_at) <= now:
        raise AppError(400, "invalid_reset_token", "This reset link is invalid or has expired. Request a new one.")
    user = load_user(db, token.user_id)
    if user is None or not user.is_active:
        raise AppError(400, "invalid_reset_token", "This reset link is invalid or has expired. Request a new one.")
    _check_password(new, user.email)
    user.password_hash = hash_password(new)
    user.must_change_password = False
    user.email_verified = True  # the link proved control of the mailbox
    token.used_at = now
    revoke_all_sessions(db, user.id)
    from app.services.notifications import notify

    notify(db, [user.id], "account.password_reset", "Your password was reset",
           "You've been signed out everywhere. If this wasn't you, contact the EcoLoop team.", "/account", email=True)
    audit.record(db, "auth.password_reset", actor_id=user.id, entity_type="user", entity_id=user.id, ip=client.ip)
    db.commit()


# --- Email confirmation ------------------------------------------------------------------
VERIFY_HOURS = 48


def send_verification_email(db: Session, user: User) -> None:
    """Issue a single-use confirmation link (older unused links stop working)."""
    settings = get_settings()
    if user.email_verified:
        return
    now = utcnow()
    db.execute(update(EmailVerificationToken)
               .where(EmailVerificationToken.user_id == user.id, EmailVerificationToken.used_at.is_(None))
               .values(used_at=now))
    raw = new_opaque_token()
    db.add(EmailVerificationToken(user_id=user.id, token_hash=hash_token(raw), expires_at=now + timedelta(hours=VERIFY_HOURS)))
    db.flush()
    link = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={raw}"
    if settings.smtp_configured:
        from app.services.notifications import queue_email

        queue_email(user.email, "Confirm your EcoLoop email address",
                    f"Welcome to EcoLoop!\n\nConfirm your email address within {VERIFY_HOURS} hours:\n{link}\n\n"
                    "If you didn't create an EcoLoop account, you can ignore this email.")
    elif not settings.is_production:
        logger.info("Email confirmation link (email not configured)", extra={"link": link})


def confirm_email(db: Session, raw: str, client: Client) -> User:
    now = utcnow()
    token = db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.token_hash == hash_token(raw)).with_for_update())
    if token is None or token.used_at is not None or as_utc(token.expires_at) <= now:
        raise AppError(400, "invalid_verification_token", "This confirmation link is invalid or has expired. Request a new one.")
    user = load_user(db, token.user_id)
    if user is None:
        raise AppError(400, "invalid_verification_token", "This confirmation link is invalid or has expired. Request a new one.")
    token.used_at = now
    user.email_verified = True
    audit.record(db, "auth.email_verified", actor_id=user.id, entity_type="user", entity_id=user.id, ip=client.ip)
    db.commit()
    return user


# --- Admin bootstrap -----------------------------------------------------------------
def ensure_admin(db: Session, email: str, initial_password: str | None) -> str:
    """Grant ADMIN to an account, creating it if needed (bootstrap CLI only).

    New accounts get ``initial_password`` and must change it at first sign-in.
    Existing accounts keep their password and simply gain the role.
    """
    user = get_user_by_email(db, email)
    if user is None:
        if not initial_password:
            raise AppError(400, "password_required",
                           f"{email} has no account yet; set ADMIN_INITIAL_PASSWORD to create it.")
        user = User(email=email, password_hash=hash_password(initial_password),
                    must_change_password=True, onboarding_completed=True)
        user.profile = Profile(full_name="Administrator")
        db.add(user)
        db.flush()
        outcome = "created"
    else:
        outcome = "updated"
    if Role.ADMIN not in user.role_set:
        user.roles.append(UserRole(role=Role.ADMIN.value))
    else:
        outcome = "unchanged" if outcome == "updated" else outcome
    user.onboarding_completed = True
    audit.record(db, "admin.role_granted", entity_type="user", entity_id=user.id,
                 details={"role": "admin", "source": "cli", "outcome": outcome})
    db.commit()
    return outcome
