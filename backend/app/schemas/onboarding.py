"""Onboarding and organization payloads, with per-role requirements."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from app.models.catalog import (
    DonorType,
    EwasteCategory,
    FoodCategory,
    OrganizationKind,
    VehicleType,
    VerificationStatus,
    Weekday,
)
from app.models.enums import Role
from app.schemas.common import normalise_email
from app.schemas.validators import check_person_name, check_phone, check_postal_code


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def _required(value: str) -> str:
    cleaned = _clean(value)
    if not cleaned:
        raise ValueError("This field is required.")
    return cleaned


def _email_or_none(value: str | None) -> str | None:
    return normalise_email(value) if value else None


def _website_or_none(value: str | None) -> str | None:
    if value and not value.lower().startswith(("http://", "https://")):
        value = "https://" + value
    return value


Clean = Annotated[str | None, AfterValidator(_clean)]
ContactEmail = Annotated[str | None, AfterValidator(_clean), AfterValidator(_email_or_none)]
Website = Annotated[str | None, AfterValidator(_clean), AfterValidator(_website_or_none)]
Required = Annotated[str, AfterValidator(_required)]
Phone = Annotated[str, Field(min_length=6, max_length=32), AfterValidator(_required), AfterValidator(check_phone)]
OptionalPhone = Annotated[str | None, AfterValidator(_clean), AfterValidator(check_phone)]
PersonName = Annotated[str, AfterValidator(_required), AfterValidator(check_person_name)]


class LocationIn(BaseModel):
    address_line: Required = Field(max_length=500)
    city: Required = Field(max_length=120)
    region: Clean = Field(default=None, max_length=120)
    postal_code: Clean = Field(default=None, max_length=20)
    country: str = Field(pattern=r"^[A-Za-z]{2}$")
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

    @field_validator("country")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @model_validator(mode="after")
    def _postal(self) -> "LocationIn":
        self.postal_code = check_postal_code(self.postal_code, self.country)
        return self


class OrganizationBase(BaseModel):
    name: Required = Field(min_length=2, max_length=200)
    registration_number: Clean = Field(default=None, max_length=100)
    description: Clean = Field(default=None, max_length=1000)
    contact_phone: OptionalPhone = Field(default=None, max_length=32)
    contact_email: ContactEmail = Field(default=None, max_length=320)
    website: Website = Field(default=None, max_length=500)
    # None = same as the person's own location.
    location: LocationIn | None = None


class NgoDetails(OrganizationBase):
    registration_number: Required = Field(max_length=100)
    service_radius_km: float = Field(ge=1, le=200)
    daily_meal_capacity: int = Field(ge=1, le=1_000_000)
    accepted_food_categories: list[FoodCategory] = Field(min_length=1)


class RecyclerDetails(OrganizationBase):
    # Recycling authorization / licence number.
    registration_number: Required = Field(max_length=100)
    service_radius_km: float = Field(ge=1, le=500)
    monthly_capacity_kg: float = Field(gt=0, le=10_000_000)
    accepted_ewaste_categories: list[EwasteCategory] = Field(min_length=1)


class FoodBusinessDetails(OrganizationBase):
    pass


class FoodDonorDetails(BaseModel):
    donor_type: DonorType
    business: FoodBusinessDetails | None = None

    @model_validator(mode="after")
    def _business_required(self) -> FoodDonorDetails:
        if self.donor_type != DonorType.INDIVIDUAL and self.business is None:
            raise ValueError("Enter your business details.")
        if self.donor_type == DonorType.INDIVIDUAL:
            self.business = None
        return self


class VolunteerDetails(BaseModel):
    vehicle_type: VehicleType
    availability_days: list[Weekday] = Field(min_length=1)
    service_radius_km: float = Field(ge=1, le=100)


class OnboardingRequest(BaseModel):
    full_name: PersonName = Field(max_length=200)
    phone: Phone
    # Only for accounts without a password (e.g. Google sign-ups). Optional.
    password: str | None = Field(default=None, max_length=128)
    location: LocationIn
    roles: list[Role] = Field(min_length=1, max_length=5)
    food_donor: FoodDonorDetails | None = None
    ngo: NgoDetails | None = None
    recycler: RecyclerDetails | None = None
    volunteer: VolunteerDetails | None = None

    @field_validator("roles")
    @classmethod
    def _roles(cls, v: list[Role]) -> list[Role]:
        if not set(v) <= Role.self_assignable():
            raise ValueError("You can't choose that role.")
        return sorted(set(v))

    @model_validator(mode="after")
    def _details_for_each_role(self) -> OnboardingRequest:
        needs = {
            Role.FOOD_DONOR: ("food_donor", "food donor"),
            Role.NGO: ("ngo", "NGO"),
            Role.RECYCLER: ("recycler", "recycler"),
            Role.VOLUNTEER: ("volunteer", "volunteer"),
        }
        for role, (field, label) in needs.items():
            if role in self.roles and getattr(self, field) is None:
                raise ValueError(f"Enter your {label} details.")
            if role not in self.roles:
                setattr(self, field, None)  # ignore details for roles not chosen
        return self


class AddRolesRequest(BaseModel):
    """Roles to add after onboarding. Details are needed only for roles that
    don't already have them (e.g. an NGO role removed and re-added keeps its
    organization). Organization locations default to the profile location."""

    roles: list[Role] = Field(min_length=1, max_length=5)
    food_donor: FoodDonorDetails | None = None
    ngo: NgoDetails | None = None
    recycler: RecyclerDetails | None = None
    volunteer: VolunteerDetails | None = None

    @field_validator("roles")
    @classmethod
    def _roles(cls, v: list[Role]) -> list[Role]:
        if not set(v) <= Role.self_assignable():
            raise ValueError("You can't choose that role.")
        return sorted(set(v))


# --- Updates after onboarding -------------------------------------------------------
class OrganizationUpdate(BaseModel):
    """Partial update by the owner. Changing the name or registration number of
    a verified organization sends it back for verification."""

    name: Clean = Field(default=None, min_length=2, max_length=200)
    registration_number: Clean = Field(default=None, max_length=100)
    description: Clean = Field(default=None, max_length=1000)
    contact_phone: OptionalPhone = Field(default=None, max_length=32)
    contact_email: ContactEmail = Field(default=None, max_length=320)
    website: Website = Field(default=None, max_length=500)
    business_type: DonorType | None = None
    location: LocationIn | None = None
    service_radius_km: float | None = Field(default=None, ge=1, le=500)
    daily_meal_capacity: int | None = Field(default=None, ge=1, le=1_000_000)
    monthly_capacity_kg: float | None = Field(default=None, gt=0, le=10_000_000)
    accepted_food_categories: list[FoodCategory] | None = Field(default=None, min_length=1)
    accepted_ewaste_categories: list[EwasteCategory] | None = Field(default=None, min_length=1)


class LocationOut(BaseModel):
    address_line: str
    city: str
    region: str | None
    postal_code: str | None
    country: str
    latitude: float
    longitude: float


class OrganizationOut(BaseModel):
    id: uuid.UUID
    kind: OrganizationKind
    name: str
    business_type: DonorType | None
    registration_number: str | None
    description: str | None
    contact_phone: str | None
    contact_email: str | None
    website: str | None
    location: LocationOut
    service_radius_km: float | None
    daily_meal_capacity: int | None
    monthly_capacity_kg: float | None
    accepted_food_categories: list[FoodCategory] | None
    accepted_ewaste_categories: list[EwasteCategory] | None
    verification_status: VerificationStatus
    verification_note: str | None
    created_at: datetime


class VolunteerOut(BaseModel):
    vehicle_type: VehicleType
    availability_days: list[Weekday]
    service_radius_km: float


class VerificationDecision(BaseModel):
    decision: VerificationStatus
    note: Clean = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _final(self) -> VerificationDecision:
        if self.decision == VerificationStatus.PENDING:
            raise ValueError("Choose verify or reject.")
        if self.decision == VerificationStatus.REJECTED and not self.note:
            raise ValueError("Give a reason so the organization knows what to fix.")
        return self


class AdminOrganizationOut(OrganizationOut):
    owner_email: str
    owner_name: str
