from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.models.ewaste import EwasteStatus, ItemCondition
from app.schemas.food import AwareDatetime, Clean, Party, RatingBrief, TimelineEvent
from app.schemas.onboarding import LocationIn, LocationOut


class ClassifyRequest(BaseModel):
    file_id: uuid.UUID


class CandidateOut(BaseModel):
    category: str
    label: str
    likelihood: float


class ClassificationOut(BaseModel):
    prediction_id: uuid.UUID
    status: str  # ok | low_confidence | unavailable | error
    provider: str
    model_version: str | None
    predicted_category: str | None
    confidence: float | None
    top: list[CandidateOut]
    requires_manual_selection: bool
    threshold: float
    created_at: datetime
    message: str
    # Short diagnostic code when status is "error" (e.g. "http_429", "empty_reply_length"); never sensitive.
    error_code: str | None = None


class ItemIn(BaseModel):
    photo_file_id: uuid.UUID | None = None
    prediction_id: uuid.UUID | None = None
    confirmed_category: str = Field(min_length=2, max_length=40)
    description: Clean = Field(default=None, max_length=300)
    quantity: int = Field(ge=1, le=1000)
    approx_weight_kg: float | None = Field(default=None, gt=0, le=10_000)
    condition: ItemCondition = ItemCondition.UNKNOWN


class EwasteRequestCreate(BaseModel):
    items: list[ItemIn] = Field(min_length=1, max_length=50)
    pickup_location: LocationIn
    preferred_from: AwareDatetime
    preferred_to: AwareDatetime
    notes: Clean = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _window(self) -> EwasteRequestCreate:
        if self.preferred_to <= self.preferred_from:
            raise ValueError("The end of the preferred time window must be after its start.")
        return self


class ChooseRecycler(BaseModel):
    organization_id: uuid.UUID


class SchedulePickup(BaseModel):
    scheduled_for: AwareDatetime
    collector_name: Clean = Field(default=None, max_length=200)
    collector_phone: Clean = Field(default=None, max_length=32, pattern=r"^\+?[0-9()\-\s]*$")
    notes: Clean = Field(default=None, max_length=500)


class RecordReceipt(BaseModel):
    received_weight_kg: float = Field(ge=0, le=100_000)
    notes: Clean = Field(default=None, max_length=1000)


class Reason(BaseModel):
    reason: Clean = Field(default=None, max_length=500)


class ItemOut(BaseModel):
    id: uuid.UUID
    photo_url: str | None
    ai_predicted_category: str | None
    ai_predicted_label: str | None
    ai_confidence: float | None
    confirmed_category: str
    confirmed_label: str
    ai_agreed: bool | None  # None when no AI suggestion was made
    description: str | None
    quantity: int
    approx_weight_kg: float | None
    condition: ItemCondition


class EwastePickupOut(BaseModel):
    scheduled_for: datetime
    collector_name: str | None
    collector_phone: str | None
    picked_up_at: datetime | None
    notes: str | None


class EwasteRequestOut(BaseModel):
    id: uuid.UUID
    status: EwasteStatus
    status_note: str | None
    viewer_role: str  # citizen | recycler | admin
    items: list[ItemOut]
    total_items: int
    estimated_weight_kg: float | None
    location: LocationOut | None
    approx_latitude: float
    approx_longitude: float
    city: str
    distance_km: float | None = None
    preferred_from: datetime
    preferred_to: datetime
    notes: str | None
    recycler: Party | None
    recycler_id: uuid.UUID | None
    recycler_rating: RatingBrief | None = None
    citizen: Party | None
    citizen_id: uuid.UUID | None = None  # for the recycler and admins
    citizen_rating: RatingBrief | None = None
    pickup: EwastePickupOut | None
    received_weight_kg: float | None
    received_notes: str | None
    created_at: datetime
    completed_at: datetime | None
    timeline: list[TimelineEvent] | None = None


class EwasteRequestList(BaseModel):
    items: list[EwasteRequestOut]
    total: int


class RecyclerMatch(BaseModel):
    organization_id: uuid.UUID
    name: str
    city: str
    distance_km: float
    score: float
    eligible: bool
    reasons: list[str]
    missing_categories: list[str]
    rating: RatingBrief | None = None


class EwasteSummary(BaseModel):
    completed_collections: int
    items_collected: int
    recycled_weight_kg: float
    recycled_weight_note: str
    items_by_category: dict[str, int]
    active_recyclers: int
    open_requests: int
