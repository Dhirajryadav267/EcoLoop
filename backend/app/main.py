"""EcoLoop API entry point."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html, get_swagger_ui_oauth2_redirect_html
from fastapi.responses import HTMLResponse, JSONResponse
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
        docs_url=None,  # served below with a responsive stylesheet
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

    @app.get("/api/docs", include_in_schema=False)
    def swagger_ui() -> HTMLResponse:
        page = get_swagger_ui_html(
            openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
            title="EcoLoop API",
            oauth2_redirect_url="/api/docs/oauth2-redirect",
            swagger_ui_parameters={"persistAuthorization": True, "displayRequestDuration": True, "docExpansion": "list"},
        )
        html = page.body.decode().replace("</head>", f"<style>{SWAGGER_CSS}</style></head>", 1)
        return HTMLResponse(html)

    @app.get("/api/docs/oauth2-redirect", include_in_schema=False)
    def swagger_redirect() -> HTMLResponse:
        return get_swagger_ui_oauth2_redirect_html()

    return app


# Swagger UI is fixed-width by default: long paths, badges and tables spill out
# of narrow windows and the in-app frame. These rules let everything wrap.
SWAGGER_CSS = """
html,body{margin:0;background:#fff;overflow-x:hidden}
.swagger-ui,.swagger-ui *{box-sizing:border-box}
.swagger-ui .wrapper{max-width:100%;padding:0 20px}
.swagger-ui .information-container .info{margin:24px 0 12px}
.swagger-ui .info .title{display:flex;flex-wrap:wrap;align-items:center;gap:6px;font-size:28px;color:#0f2e1d}
.swagger-ui .info .title small{position:static;top:auto;margin:0}
.swagger-ui .info .title small pre{margin:0}
.swagger-ui .info p,.swagger-ui .info li{overflow-wrap:anywhere}
.swagger-ui .scheme-container{box-shadow:none;border-top:1px solid #e5e7eb;border-bottom:1px solid #e5e7eb;padding:14px 0;margin:0 0 12px}
.swagger-ui .scheme-container .schemes{display:flex;flex-wrap:wrap;gap:10px;justify-content:flex-end}
.swagger-ui .opblock-tag{flex-wrap:wrap;gap:4px;font-size:20px}
.swagger-ui .opblock-tag small{flex:1 1 200px;padding:0 0 0 10px}
.swagger-ui .opblock .opblock-summary{flex-wrap:wrap;row-gap:4px;min-width:0}
.swagger-ui .opblock .opblock-summary-control{min-width:0}
.swagger-ui .opblock .opblock-summary-path,.swagger-ui .opblock .opblock-summary-path__deprecated{max-width:100%;min-width:0;word-break:break-all;flex-shrink:1}
.swagger-ui .opblock .opblock-summary-description{flex:1 1 180px;min-width:0;overflow-wrap:anywhere}
.swagger-ui .opblock .opblock-summary-path-description-wrapper{flex:1 1 0;min-width:0;flex-wrap:wrap;padding-left:4px}
.swagger-ui .opblock .opblock-summary-control{flex-wrap:nowrap}
.swagger-ui .opblock-body,.swagger-ui .opblock-section{min-width:0}
.swagger-ui .table-container,.swagger-ui .responses-inner,.swagger-ui .model-box{overflow-x:auto;max-width:100%}
.swagger-ui table{width:100%}
.swagger-ui .parameters-col_description input,.swagger-ui .parameters-col_description select,.swagger-ui .parameters-col_description textarea{max-width:100%}
.swagger-ui pre,.swagger-ui .microlight,.swagger-ui .highlight-code{max-width:100%;overflow-x:auto;white-space:pre-wrap;word-break:break-all}
.swagger-ui .opblock-description-wrapper p,.swagger-ui .renderedMarkdown p{overflow-wrap:anywhere}
.swagger-ui .dialog-ux .modal-ux{width:calc(100% - 24px);max-width:650px;max-height:calc(100vh - 40px);overflow-y:auto}
.swagger-ui .auth-container input[type=text],.swagger-ui .auth-container input[type=password]{max-width:100%}
.swagger-ui .btn.authorize{border-color:#166534;color:#166534}
.swagger-ui .btn.authorize svg{fill:#166534}
@media (max-width:640px){
  .swagger-ui .wrapper{padding:0 10px}
  .swagger-ui .info .title{font-size:22px}
  .swagger-ui .opblock .opblock-summary-method{min-width:56px;padding:6px 0;font-size:12px}
  .swagger-ui .opblock .opblock-summary-path{font-size:13px;padding:0 6px}
  .swagger-ui .opblock .opblock-summary-description{flex-basis:100%;padding-left:6px;font-size:12px}
  .swagger-ui .opblock-tag{font-size:18px;padding:10px 4px}
  .swagger-ui .opblock-tag small{display:none}
  .swagger-ui .parameters-col_name{width:35%}
}
"""


app = create_app()
