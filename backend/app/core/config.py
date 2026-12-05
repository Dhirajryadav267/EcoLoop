"""Application configuration.

EcoLoop runs on Vercel (frontend + serverless API) with Supabase (PostgreSQL
and Storage). All settings come from environment variables: set them in the
Vercel project settings for deployments, or in ``backend/.env`` when running
the API from a terminal. Secrets are never hard-coded and never sent to the
frontend.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
_EPHEMERAL_KEY: str | None = None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application -------------------------------------------------------
    APP_NAME: str = "EcoLoop"
    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: Literal["json", "console"] = "console"
    # Public URL of the site (e.g. https://ecoloop.vercel.app). Used for
    # OAuth redirects back to the app.
    FRONTEND_URL: str = "http://localhost:5173"
    # Only needed when the frontend is served from a different origin than
    # the API. On Vercel both share one domain, so this can stay empty.
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # --- Security ----------------------------------------------------------
    # Required in production. Never auto-generated: a random per-instance key
    # would break sessions across serverless instances.
    SECRET_KEY: SecretStr = SecretStr("")
    ACCESS_TOKEN_MINUTES: int = 15
    REFRESH_TOKEN_DAYS: int = 30
    PASSWORD_RESET_MINUTES: int = 30

    # --- Email via SMTP (optional; e.g. Gmail with an app password) ---------
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    SMTP_FROM: str = ""
    SMTP_STARTTLS: bool = True

    # --- Database: Supabase PostgreSQL (required) ---------------------------
    # Use the Supabase *transaction pooler* connection string (port 6543).
    DATABASE_URL: str = ""
    DATABASE_ECHO: bool = False
    # "null" opens a connection per request, which suits serverless functions
    # because Supabase's pooler does the pooling. "auto" = "null" on Vercel.
    DATABASE_POOL: Literal["auto", "queue", "null"] = "auto"
    # Set automatically by Vercel in its build and runtime environments.
    VERCEL: str = ""

    # --- Storage: Supabase Storage ------------------------------------------
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: SecretStr = SecretStr("")
    SUPABASE_STORAGE_BUCKET: str = ""
    MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024

    # --- Google OAuth (optional) --------------------------------------------
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: SecretStr = SecretStr("")
    GOOGLE_REDIRECT_URI: str = ""

    # --- NVIDIA Build (optional) -------------------------------------------
    NVIDIA_API_KEY: SecretStr = SecretStr("")
    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
    NVIDIA_MODEL: str = ""
    NVIDIA_VISION_MODEL: str = ""
    NVIDIA_TIMEOUT_SECONDS: float = 20.0
    # Below this model-reported likelihood, the user must pick the category.
    EWASTE_CONFIDENCE_THRESHOLD: float = 0.6

    # --- Maps --------------------------------------------------------------
    # Nominatim's usage policy requires an identifying User-Agent with contact.
    NOMINATIM_URL: str = "https://nominatim.openstreetmap.org"
    NOMINATIM_USER_AGENT: str = ""
    OSRM_URL: str = ""

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip().startswith("["):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalise_database_url(cls, value: str) -> str:
        # Supabase hands out ``postgres://`` / ``postgresql://`` URLs;
        # SQLAlchemy needs the psycopg 3 driver named explicitly.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    # --- Derived flags (safe to expose: booleans only, never values) --------
    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def on_vercel(self) -> bool:
        return self.VERCEL == "1"

    @property
    def use_null_pool(self) -> bool:
        if self.DATABASE_POOL == "auto":
            return self.on_vercel
        return self.DATABASE_POOL == "null"

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def signing_key(self) -> str:
        """Key for signing tokens. Production requires SECRET_KEY (enforced by
        validate_for_runtime); other environments fall back to a per-process
        random key, so sessions simply reset when the process restarts."""
        key = self.SECRET_KEY.get_secret_value()
        if key:
            return key
        global _EPHEMERAL_KEY
        if _EPHEMERAL_KEY is None:
            import secrets

            _EPHEMERAL_KEY = secrets.token_urlsafe(48)
        return _EPHEMERAL_KEY

    @property
    def nvidia_vision_configured(self) -> bool:
        return bool(self.NVIDIA_API_KEY.get_secret_value() and self.NVIDIA_VISION_MODEL)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.SMTP_HOST and self.SMTP_FROM)

    @property
    def google_oauth_configured(self) -> bool:
        return bool(
            self.GOOGLE_CLIENT_ID
            and self.GOOGLE_CLIENT_SECRET.get_secret_value()
            and self.GOOGLE_REDIRECT_URI
        )

    @property
    def nvidia_configured(self) -> bool:
        return bool(self.NVIDIA_API_KEY.get_secret_value() and self.NVIDIA_MODEL)

    @property
    def storage_configured(self) -> bool:
        return bool(
            self.SUPABASE_URL
            and self.SUPABASE_SERVICE_ROLE_KEY.get_secret_value()
            and self.SUPABASE_STORAGE_BUCKET
        )

    def validate_for_runtime(self) -> list[str]:
        """Return configuration problems that must block startup."""
        problems: list[str] = []
        if not self.DATABASE_URL:
            problems.append("DATABASE_URL is not set.")
        # SQLite exists only as a disposable database for the automated tests.
        elif self.is_sqlite and self.ENVIRONMENT != "test":
            problems.append("DATABASE_URL must point to Supabase PostgreSQL.")
        if self.ENVIRONMENT == "production":
            if len(self.SECRET_KEY.get_secret_value()) < 32:
                problems.append("SECRET_KEY must be set to at least 32 characters in production.")
            if not self.storage_configured:
                problems.append(
                    "SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and SUPABASE_STORAGE_BUCKET "
                    "are required in production."
                )
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
