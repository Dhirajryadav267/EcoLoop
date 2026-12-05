from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import Role
from app.schemas.common import normalise_email
from app.schemas.onboarding import OrganizationOut, VolunteerOut

__all__ = ["normalise_email"]


class _EmailIn(BaseModel):
    email: str = Field(max_length=320)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalise_email(v)


class RegisterRequest(_EmailIn):
    password: str = Field(max_length=128)
    full_name: str = Field(min_length=1, max_length=200)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Enter your name.")
        return v


class LoginRequest(_EmailIn):
    password: str = Field(max_length=128)


class ForgotPasswordRequest(_EmailIn):
    pass


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str | None = Field(default=None, max_length=128)
    new_password: str = Field(max_length=128)


class ProfileOut(BaseModel):
    full_name: str
    phone: str | None
    address_line: str | None
    city: str | None
    region: str | None
    postal_code: str | None
    country: str | None
    latitude: float | None
    longitude: float | None


class MeResponse(BaseModel):
    id: uuid.UUID
    email: str
    email_verified: bool
    roles: list[Role]
    onboarding_completed: bool
    must_change_password: bool
    has_password: bool
    google_linked: bool
    created_at: datetime
    profile: ProfileOut | None
    organizations: list[OrganizationOut]
    volunteer: VolunteerOut | None


class SessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: MeResponse


class ProvidersResponse(BaseModel):
    google: bool
    password_reset_email: bool


class MessageResponse(BaseModel):
    message: str
