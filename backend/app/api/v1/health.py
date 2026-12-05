from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text

from app import __version__
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_engine
from app.services import storage
from app.schemas.health import (
    ComponentHealth,
    LivenessResponse,
    ReadinessResponse,
    ServicesResponse,
)

router = APIRouter(prefix="/health", tags=["health"])
logger = logging.getLogger(__name__)


def _check_database() -> ComponentHealth:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return ComponentHealth(status="ok")
    except AppError as exc:  # DATABASE_URL missing
        return ComponentHealth(status="not_configured", detail=exc.message)
    except Exception:  # noqa: BLE001 - any driver error means "not ready"
        logger.exception("Database health check failed")
        return ComponentHealth(status="unavailable", detail="Database is not reachable.")


def _check_storage(settings: Settings) -> ComponentHealth:
    """Really reach the bucket, so misconfigured keys show up on /status."""
    if not settings.storage_configured:
        return ComponentHealth(status="not_configured", detail="Supabase Storage is not configured, so photo and document uploads are off.")
    try:
        info = storage.bucket_info()
    except AppError as exc:
        return ComponentHealth(status="unavailable", detail=exc.message)
    if info.public:
        return ComponentHealth(status="unavailable", detail="The storage bucket is public; make it private in Supabase.")
    return ComponentHealth(status="ok")


def _configured(flag: bool, missing_hint: str) -> ComponentHealth:
    return ComponentHealth(status="ok") if flag else ComponentHealth(
        status="not_configured", detail=missing_hint
    )


@router.get("", response_model=LivenessResponse, summary="Liveness probe")
def liveness(settings: Settings = Depends(get_settings)) -> LivenessResponse:
    return LivenessResponse(
        status="ok",
        service="ecoloop-api",
        version=__version__,
        environment=settings.ENVIRONMENT,
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe (checks configuration and database connectivity)",
    responses={503: {"model": ReadinessResponse}},
)
def readiness(response: Response, settings: Settings = Depends(get_settings)) -> ReadinessResponse:
    database = _check_database()
    if database.status != "ok" or settings.validate_for_runtime():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(status="degraded", database=database)
    return ReadinessResponse(status="ok", database=database)


@router.get("/services", response_model=ServicesResponse, summary="Integration status")
def services(settings: Settings = Depends(get_settings)) -> ServicesResponse:
    problems = settings.validate_for_runtime()
    if settings.is_sqlite:
        backend = "sqlite"
    elif settings.DATABASE_URL.startswith("postgresql"):
        backend = "postgresql"
    else:
        backend = "other"
    return ServicesResponse(
        # Problems name settings only (never values), so they are safe to show.
        configuration=ComponentHealth(status="ok")
        if not problems
        else ComponentHealth(status="unavailable", detail=" ".join(problems)),
        database=_check_database(),
        database_backend=backend,
        storage=_check_storage(settings),
        google_oauth=_configured(
            settings.google_oauth_configured,
            "Google Sign-In is off. Email and password sign-in is unaffected.",
        ),
        nvidia_ai=_configured(
            settings.nvidia_configured,
            "AI assistance is off. All workflows use their non-AI fallbacks.",
        ),
        email=_configured(
            settings.smtp_configured,
            "Email is off, so password-reset links can't be sent.",
        ),
        geocoding=_configured(
            bool(settings.NOMINATIM_USER_AGENT),
            "Address lookup is off until NOMINATIM_USER_AGENT is set.",
        ),
        routing=_configured(
            bool(settings.OSRM_URL),
            "Routing is off. Maps show straight-line distance only.",
        ),
    )


@router.get("/purge-deleted-accounts", include_in_schema=False)
def purge_deleted_accounts() -> dict[str, int]:
    """Called daily by Vercel Cron. Idempotent and harmless if called by anyone:
    it only erases accounts whose 30-day restore window has passed."""
    from app.db.session import _session_factory
    from app.services import accounts

    with _session_factory()() as db:
        return {"purged": accounts.purge_due(db)}
