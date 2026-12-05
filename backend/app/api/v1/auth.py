from __future__ import annotations

import logging
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_current_user, get_user_allowing_pending
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.identity import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MeResponse,
    MessageResponse,
    ProvidersResponse,
    RegisterRequest,
    ResetPasswordRequest,
    SessionResponse,
)
from app.schemas.common import normalise_email
from app.services import auth as auth_service
from app.schemas.onboarding import AddRolesRequest, OnboardingRequest
from app.services import audit, google_oauth, rate_limit
from app.services import onboarding as onboarding_service
from app.services.auth import Client, IssuedSession

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

REFRESH_COOKIE = "ecoloop_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"
GOOGLE_COOKIE_PATH = "/api/v1/auth/google"


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE, token,
        max_age=settings.REFRESH_TOKEN_DAYS * 86400,
        httponly=True, secure=settings.is_production, samesite="lax", path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, httponly=True,
                           secure=settings.is_production, samesite="lax")


def _session_response(session: IssuedSession, response: Response, settings: Settings) -> SessionResponse:
    _set_refresh_cookie(response, session.refresh_token, settings)
    response.headers["Cache-Control"] = "no-store"
    return SessionResponse(
        access_token=session.access_token, expires_in=session.expires_in, user=auth_service.to_me(session.user)
    )


@router.get("/providers", response_model=ProvidersResponse, summary="Available sign-in methods")
def providers(settings: Settings = Depends(get_settings)) -> ProvidersResponse:
    return ProvidersResponse(google=settings.google_oauth_configured, password_reset_email=settings.smtp_configured)


@router.post("/register", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest, response: Response, db: Session = Depends(get_db),
    client: Client = Depends(get_client), settings: Settings = Depends(get_settings),
) -> SessionResponse:
    rate_limit.hit(db, f"register:ip:{client.ip}", limit=10, window_seconds=3600)
    session = auth_service.register(db, body.email, body.password, body.full_name, client)
    return _session_response(session, response, settings)


@router.post("/login", response_model=SessionResponse)
def login(
    body: LoginRequest, response: Response, db: Session = Depends(get_db),
    client: Client = Depends(get_client), settings: Settings = Depends(get_settings),
) -> SessionResponse:
    rate_limit.hit(db, f"login:ip:{client.ip}", limit=50, window_seconds=900)
    rate_limit.hit(db, f"login:email:{body.email}", limit=10, window_seconds=900)
    session = auth_service.login(db, body.email, body.password, client)
    return _session_response(session, response, settings)


class ApiToken(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@router.post(
    "/token", response_model=ApiToken, summary="Get an API access token with email and password",
    description=(
        "For API clients and this documentation's **Authorize** button. Send the account's email as `username` "
        "and its password as form fields. Returns a short-lived bearer token; send it as "
        "`Authorization: Bearer <token>`. No refresh cookie or browser session is created, so this never signs "
        "anyone out of the app. Accounts that sign in only with Google have no password; set one from Account first."
    ),
)
def api_token(
    username: str = Form(..., max_length=320, description="Account email"),
    password: str = Form(..., max_length=128),
    db: Session = Depends(get_db), client: Client = Depends(get_client),
) -> ApiToken:
    try:
        email = normalise_email(username)
    except ValueError:
        raise AppError(401, "invalid_credentials", "Incorrect email or password.") from None
    rate_limit.hit(db, f"login:ip:{client.ip}", limit=50, window_seconds=900)
    rate_limit.hit(db, f"login:email:{email}", limit=10, window_seconds=900)
    token, lifetime = auth_service.issue_api_token(db, email, password, client)
    return ApiToken(access_token=token, expires_in=lifetime)


@router.post("/refresh", response_model=SessionResponse, summary="Rotate the refresh cookie and get a new access token")
def refresh(
    request: Request, response: Response, db: Session = Depends(get_db),
    client: Client = Depends(get_client), settings: Settings = Depends(get_settings),
) -> SessionResponse:
    try:
        session = auth_service.refresh_session(db, request.cookies.get(REFRESH_COOKIE), client)
    except AppError:
        _clear_refresh_cookie(response, settings)
        raise
    return _session_response(session, response, settings)


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request, response: Response, db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    auth_service.revoke_refresh_token(db, request.cookies.get(REFRESH_COOKIE))
    _clear_refresh_cookie(response, settings)
    return MessageResponse(message="Signed out.")


@router.post("/logout-all", response_model=MessageResponse, summary="Sign out on every device")
def logout_all(
    response: Response, user: User = Depends(get_user_allowing_pending), db: Session = Depends(get_db),
    client: Client = Depends(get_client), settings: Settings = Depends(get_settings),
) -> MessageResponse:
    auth_service.revoke_all_sessions(db, user.id)
    audit.record(db, "auth.logout_all", actor_id=user.id, entity_type="user", entity_id=user.id, ip=client.ip)
    db.commit()
    _clear_refresh_cookie(response, settings)
    return MessageResponse(message="Signed out on all devices.")


@router.get("/me", response_model=MeResponse)
def me(user: User = Depends(get_user_allowing_pending)) -> MeResponse:
    return auth_service.to_me(user)


@router.post("/onboarding", response_model=MeResponse, summary="Complete account setup (once)")
def onboarding(
    body: OnboardingRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db),
    client: Client = Depends(get_client),
) -> MeResponse:
    return auth_service.to_me(onboarding_service.complete_onboarding(db, user, body, client))


@router.post("/roles", response_model=MeResponse, summary="Add roles after onboarding (with their details)")
def add_roles(
    body: AddRolesRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db),
    client: Client = Depends(get_client),
) -> MeResponse:
    if not user.onboarding_completed:
        raise AppError(409, "onboarding_required", "Finish setting up your account first.")
    return auth_service.to_me(onboarding_service.add_roles(db, user, body, client))


class DeleteAccountRequest(BaseModel):
    confirm: str = Field(max_length=20)
    password: str | None = Field(default=None, max_length=128)


@router.post("/delete-account", response_model=MessageResponse, summary="Delete your own account (restorable for 30 days)")
def delete_account(body: DeleteAccountRequest, response: Response, user: User = Depends(get_user_allowing_pending),
                   db: Session = Depends(get_db), client: Client = Depends(get_client),
                   settings: Settings = Depends(get_settings)) -> MessageResponse:
    from app.core.security import verify_password
    from app.models.enums import Role
    from app.services import accounts

    if body.confirm != "DELETE":
        raise AppError(422, "confirmation_required", "Type DELETE to confirm.")
    if user.password_hash and not verify_password(body.password or "", user.password_hash):
        raise AppError(400, "wrong_password", "Your password is incorrect.")
    if Role.ADMIN in user.role_set:
        raise AppError(422, "admin_cannot_self_delete", "Administrators can't delete their own account. Ask another admin.")
    accounts.soft_delete(db, user, user.id, by_self=True, reason=None, ip=client.ip)
    db.commit()
    _clear_refresh_cookie(response, settings)
    return MessageResponse(message="Your account is deleted. Sign in within 30 days if you change your mind; after that it's erased.")


@router.post("/password/change", response_model=MessageResponse)
def change_password(
    body: ChangePasswordRequest, user: User = Depends(get_user_allowing_pending),
    db: Session = Depends(get_db), client: Client = Depends(get_client),
) -> MessageResponse:
    rate_limit.hit(db, f"pwchange:user:{user.id}", limit=10, window_seconds=900)
    auth_service.change_password(db, user, body.current_password, body.new_password, client)
    return MessageResponse(message="Password updated.")


@router.post("/password/forgot", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    body: ForgotPasswordRequest, db: Session = Depends(get_db), client: Client = Depends(get_client),
) -> MessageResponse:
    rate_limit.hit(db, f"forgot:ip:{client.ip}", limit=10, window_seconds=3600)
    rate_limit.hit(db, f"forgot:email:{body.email}", limit=3, window_seconds=3600)
    auth_service.request_password_reset(db, body.email, client)
    return MessageResponse(message="If an account exists for that email, we've sent a link to reset the password.")


@router.post("/password/reset", response_model=MessageResponse)
def reset_password(
    body: ResetPasswordRequest, db: Session = Depends(get_db), client: Client = Depends(get_client),
) -> MessageResponse:
    rate_limit.hit(db, f"reset:ip:{client.ip}", limit=20, window_seconds=3600)
    auth_service.reset_password(db, body.token, body.new_password, client)
    return MessageResponse(message="Your password has been reset. You can now sign in.")


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)


@router.post("/email/verify", response_model=MessageResponse, summary="Confirm an email address from the emailed link")
def verify_email(body: VerifyEmailRequest, db: Session = Depends(get_db), client: Client = Depends(get_client)) -> MessageResponse:
    rate_limit.hit(db, f"verify:ip:{client.ip}", limit=30, window_seconds=3600)
    auth_service.confirm_email(db, body.token, client)
    return MessageResponse(message="Your email address is confirmed.")


@router.post("/email/resend", response_model=MessageResponse, summary="Send a new confirmation email")
def resend_verification(user: User = Depends(get_user_allowing_pending), db: Session = Depends(get_db),
                        settings: Settings = Depends(get_settings)) -> MessageResponse:
    if user.email_verified:
        return MessageResponse(message="Your email address is already confirmed.")
    if not settings.smtp_configured:
        raise AppError(503, "email_unavailable", "Email isn't available right now. Please try again later.")
    rate_limit.hit(db, f"verify:resend:{user.id}", limit=3, window_seconds=3600)
    auth_service.send_verification_email(db, user)
    db.commit()
    return MessageResponse(message=f"We've sent a new confirmation link to {user.email}.")


# --- Google ----------------------------------------------------------------------
def _login_error(code: str, settings: Settings) -> RedirectResponse:
    response = RedirectResponse(f"/login?{urlencode({'error': code})}", status_code=302)
    response.delete_cookie(google_oauth.STATE_COOKIE, path=GOOGLE_COOKIE_PATH)
    return response


@router.get("/google/login", summary="Start Google Sign-In (browser redirect)")
def google_login(next: str | None = None, settings: Settings = Depends(get_settings)) -> RedirectResponse:
    if not settings.google_oauth_configured:
        return _login_error("google_unavailable", settings)
    auth = google_oauth.start(next)
    response = RedirectResponse(auth.url, status_code=302)
    response.set_cookie(
        google_oauth.STATE_COOKIE, auth.state_cookie, max_age=600, httponly=True,
        secure=settings.is_production, samesite="lax", path=GOOGLE_COOKIE_PATH,
    )
    return response


@router.get("/google/callback", summary="Google redirects here after consent", include_in_schema=False)
def google_callback(
    request: Request, code: str | None = None, state: str | None = None, error: str | None = None,
    db: Session = Depends(get_db), client: Client = Depends(get_client),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    if not settings.google_oauth_configured:
        return _login_error("google_unavailable", settings)
    if error:  # user pressed "Cancel" on Google's screen, etc.
        return _login_error("google_cancelled", settings)
    try:
        rate_limit.hit(db, f"google:ip:{client.ip}", limit=30, window_seconds=900)
        data = google_oauth.read_cookie(request.cookies.get(google_oauth.STATE_COOKIE), state)
        if not code:
            raise google_oauth.GoogleSignInError("google_state")
        tokens = google_oauth.exchange_code(code, data["verifier"])
        claims = google_oauth.verify_id_token(str(tokens.get("id_token", "")), data["nonce"])
        session = google_oauth.sign_in(db, claims, client)
    except google_oauth.GoogleSignInError as exc:
        logger.info("Google sign-in rejected", extra={"reason": exc.code})
        return _login_error(exc.code, settings)
    except AppError as exc:
        return _login_error(exc.code, settings)

    response = RedirectResponse(f"/auth/callback?next={quote(data['next'], safe='/')}", status_code=302)
    _set_refresh_cookie(response, session.refresh_token, settings)
    response.delete_cookie(google_oauth.STATE_COOKIE, path=GOOGLE_COOKIE_PATH)
    return response
