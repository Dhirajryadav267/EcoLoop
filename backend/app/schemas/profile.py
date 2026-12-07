from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.validators import check_person_name, check_phone, check_postal_code


class ProfileUpdate(BaseModel):
    """Partial update: only fields that are sent are changed."""

    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    address_line: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("full_name", "address_line", "city", "region", "postal_code", "phone")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = " ".join(v.split())
        return v or None

    @field_validator("country")
    @classmethod
    def _country(cls, v: str | None) -> str | None:
        return v.upper() if v else v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return check_phone(v)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        return check_person_name(v)

    @model_validator(mode="after")
    def _coordinates_together(self) -> "ProfileUpdate":
        sent = self.model_fields_set
        if ("latitude" in sent) != ("longitude" in sent):
            raise ValueError("Latitude and longitude must be set together.")
        if "postal_code" in sent:
            # Without a country in this update, Indian rules apply (EcoLoop's default country).
            self.postal_code = check_postal_code(self.postal_code, self.country or "IN")
        return self
