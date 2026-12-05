from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

ComponentStatus = Literal["ok", "unavailable", "not_configured"]


class LivenessResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str


class ComponentHealth(BaseModel):
    status: ComponentStatus
    detail: str | None = None


class ReadinessResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: ComponentHealth


class ServicesResponse(BaseModel):
    """Which optional integrations are active. Booleans and provider names
    only; credential values are never included."""

    configuration: ComponentHealth
    database: ComponentHealth
    database_backend: Literal["postgresql", "sqlite", "other"]
    storage: ComponentHealth
    google_oauth: ComponentHealth
    nvidia_ai: ComponentHealth
    email: ComponentHealth
    geocoding: ComponentHealth
    routing: ComponentHealth
