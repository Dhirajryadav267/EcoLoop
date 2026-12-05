from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from app.models.food import Diet, DonationStatus, QuantityUnit, RequestStatus, StorageMethod
from app.models.files import FilePurpose
from app.schemas.onboarding import LocationIn, LocationOut


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ValueError("Include a timezone (e.g. 2026-12-05T18:30:00+05:30).")
    return value


Clean = Annotated[str | None, AfterValidator(_clean)]
AwareDatetime = Annotated[datetime, AfterValidator(_aware)]
OptionalAwareDatetime = Annotated[datetime | None, AfterValidator(_aware)]


class DonationFields(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: Clean = Field(default=None, max_length=2000)
    category: str = Field(min_length=2, max_length=40)
    diet: Diet
    quantity: float = Field(gt=0, le=100_000)
    quantity_unit: QuantityUnit
    prepared_at: AwareDatetime
    storage_method: StorageMethod
    storage_temperature_c: float | None = Field(default=None, ge=-40, le=100)
    safe_until: OptionalAwareDatetime = None
    pickup_deadline: AwareDatetime
    photo_file_id: uuid.UUID | None = None
    pickup_location: LocationIn
    pickup_notes: Clean = Field(default=None, max_length=1000)
    organization_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("Give the donation a short title.")
        return v

    @model_validator(mode="after")
    def _times(self) -> DonationFields:
        if self.pickup_deadline <= self.prepared_at:
            raise ValueError("The pickup deadline must be after the preparation time.")
        if self.safe_until is not None and self.safe_until < self.pickup_deadline:
            raise ValueError("“Safe until” can't be earlier than the pickup deadline.")
        return self


class DonationCreate(DonationFields):
    publish: bool = False


class DonationUpdate(DonationFields):
    """Full replacement of the editable fields (drafts and unrequested listings)."""


class CancelRequest(BaseModel):
    reason: Clean = Field(default=None, max_length=500)


class ReasonRequired(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class FoodRequestCreate(BaseModel):
    message: Clean = Field(default=None, max_length=500)


class DecisionNote(BaseModel):
    note: Clean = Field(default=None, max_length=500)


class AssignPickup(BaseModel):
    # None = the NGO's own team (the NGO account holder) collects it.
    assignee_user_id: uuid.UUID | None = None
    notes: Clean = Field(default=None, max_length=500)


class UploadStart(BaseModel):
    purpose: FilePurpose
    content_type: str = Field(max_length=100)
    size_bytes: int = Field(gt=0)


class UploadTicketOut(BaseModel):
    file_id: uuid.UUID
    upload_url: str
    expires_in_minutes: int


class UploadOut(BaseModel):
    file_id: uuid.UUID
    status: str
    content_type: str | None
    width: int | None
    height: int | None
    url: str | None


# --- Responses ----------------------------------------------------------------------
class Party(BaseModel):
    name: str
    phone: str | None = None
    email: str | None = None


class RatingBrief(BaseModel):
    average: float | None = Field(default=None, description="Average of visible reviews, 1 decimal; null if none")
    count: int = 0


class RequestOut(BaseModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    status: RequestStatus
    message: str | None
    decision_note: str | None
    created_at: datetime
    decided_at: datetime | None
    ngo_id: uuid.UUID
    ngo_name: str
    ngo_city: str
    ngo_distance_km: float | None = None
    ngo_contact: Party | None = None  # visible to the donor once accepted
    ngo_rating: RatingBrief | None = None


class PickupOut(BaseModel):
    assignee_name: str | None
    assignee_phone: str | None
    assignee_is_ngo_team: bool
    assigned_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None
    notes: str | None


class TimelineEvent(BaseModel):
    action: str
    at: datetime
    note: str | None = None
    by: str | None = Field(default=None, description="Who did it: an organization's name or the person's name; null for automatic steps")


class DonationOut(BaseModel):
    id: uuid.UUID
    status: DonationStatus
    status_note: str | None
    title: str
    description: str | None
    category: str
    category_label: str
    diet: Diet
    quantity: float
    quantity_unit: QuantityUnit
    prepared_at: datetime
    storage_method: StorageMethod
    storage_temperature_c: float | None
    safe_until: datetime | None
    pickup_deadline: datetime
    pickup_notes: str | None
    photo_url: str | None
    photo_file_id: uuid.UUID | None
    donor_name: str
    donor_organization: str | None
    donor_id: uuid.UUID | None = None
    donor_rating: RatingBrief | None = None
    # Exact address & coordinates only for the donor, the accepted NGO and the
    # assigned collector; others see the city and a ~1 km approximate point.
    location: LocationOut | None
    approx_latitude: float
    approx_longitude: float
    city: str
    distance_km: float | None = None
    published_at: datetime | None
    created_at: datetime
    completed_at: datetime | None
    # Role-specific extras
    viewer_role: str  # donor | ngo | collector | admin | public
    donor_contact: Party | None = None
    requests: list[RequestOut] | None = None  # donor/admin
    my_request: RequestOut | None = None  # NGO viewer
    accepted_ngo: Party | None = None
    pickup: PickupOut | None = None
    can_request: bool = False
    timeline: list[TimelineEvent] | None = None


class DonationList(BaseModel):
    items: list[DonationOut]
    total: int


class MatchOut(BaseModel):
    organization_id: uuid.UUID
    name: str
    city: str
    distance_km: float
    score: float
    reasons: list[str]
    has_requested: bool


class VolunteerCandidate(BaseModel):
    user_id: uuid.UUID
    name: str
    distance_km: float
    vehicle_type: str
    available_today: bool


class FoodSummary(BaseModel):
    completed_donations: int
    quantity_by_unit: dict[str, float]
    estimated_meals: float
    estimated_meals_note: str
    active_donors_30d: int
    participating_ngos: int
    completion_rate: float | None
    completion_rate_note: str
    open_donations: int
