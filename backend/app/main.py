"""EcoLoop API entry point."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask

from app import __version__
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.services import notifications

logger = logging.getLogger("app")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.LOG_LEVEL, settings.LOG_FORMAT)

    # With incomplete configuration the app still starts, so health endpoints
    # (and the /status page) can say exactly what is missing. Every other
    # endpoint answers 503 until the configuration is fixed.
    problems = settings.validate_for_runtime()
    if problems:
        logger.error("Configuration incomplete; API is in degraded mode", extra={"problems": problems})

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "EcoLoop API starting",
            extra={
                "environment": settings.ENVIRONMENT,
                "database": "sqlite" if settings.is_sqlite else "postgresql",
                "storage": settings.storage_configured,
                "vercel": settings.on_vercel,
                "google_oauth": settings.google_oauth_configured,
                "nvidia_ai": settings.nvidia_configured,
            },
        )
        yield

    app = FastAPI(
        title="EcoLoop API",
        description="Food rescue and e-waste collection platform. Give Waste a New Way Forward.",
        version=__version__,
        # Everything lives under /api so one Vercel rewrite routes it all to
        # the Python function; other paths are served by the React app.
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        incoming = request.headers.get("x-request-id", "")
        # Accept a caller-supplied id only if it is short and plain.
        request_id = incoming if 0 < len(incoming) <= 64 and incoming.isascii() else uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        path = request.url.path
        if problems and not (
            path.startswith(f"{settings.API_V1_PREFIX}/health")
            or path.startswith("/api/docs")
            or path.startswith("/api/redoc")
            or path == f"{settings.API_V1_PREFIX}/openapi.json"
        ):
            response: Response = JSONResponse(
                {
                    "error": {
                        "code": "service_misconfigured",
                        "message": "The service is not fully configured yet. See /status for details.",
                        "request_id": request_id,
                    }
                },
                status_code=503,
            )
        else:
            outbox, token = notifications.start_outbox()
            try:
                response = await call_next(request)
            finally:
                notifications.end_outbox(token)
            if outbox:
                # Account emails go out after the response, so users never wait for SMTP.
                response.background = BackgroundTask(notifications.send_all, list(outbox))
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        # API responses are per-user and change often (e.g. unread counts): never cache them.
        if path.startswith(settings.API_V1_PREFIX):
            response.headers.setdefault("Cache-Control", "no-store")
        logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
