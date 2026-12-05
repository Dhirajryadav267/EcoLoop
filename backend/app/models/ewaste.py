"""E-waste collection: categories, requests, items, pickups and AI prediction logs."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import sql_in


class EwasteStatus(StrEnum):
    REQUESTED = "requested"
    AI_CLASSIFIED = "ai_classified"
    USER_CONFIRMED = "user_confirmed"
    MATCHED = "matched"
    ACCEPTED = "accepted"
    PICKUP_SCHEDULED = "pickup_scheduled"
    PICKED_UP = "picked_up"
    RECEIVED_BY_RECYCLER = "received_by_recycler"
    PROCESSING = "processing"
    RECYCLED = "recycled"
    COMPLETED = "completed"
    REJECTED = "rejected"  # the chosen recycler declined; the citizen can choose another
    CANCELLED = "cancelled"


ACTIVE_RECYCLER_STATUSES = {
    EwasteStatus.ACCEPTED, EwasteStatus.PICKUP_SCHEDULED, EwasteStatus.PICKED_UP,
    EwasteStatus.RECEIVED_BY_RECYCLER, EwasteStatus.PROCESSING, EwasteStatus.RECYCLED,
}


class ItemCondition(StrEnum):
    WORKING = "working"
    REPAIRABLE = "repairable"
    NOT_WORKING = "not_working"
    UNKNOWN = "unknown"


class PredictionStatus(StrEnum):
    OK = "ok"  # confident enough to pre-select (the user still confirms)
    LOW_CONFIDENCE = "low_confidence"  # shown as a hint; user must choose
    UNAVAILABLE = "unavailable"  # no classifier configured
    ERROR = "error"  # provider failed or returned something unusable


class EwasteCategoryRow(Base):
    __tablename__ = "ewaste_categories"

    slug: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AiPredictionLog(UUIDPrimaryKeyMixin, Base):
    """Every classification attempt, successful or not (no image bytes stored)."""

    __tablename__ = "ai_prediction_logs"

    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    file_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("stored_files.id", ondelete="SET NULL"))
    task: Mapped[str] = mapped_column(String(40), nullable=False, default="ewaste_classification")
    provider: Mapped[str] = mapped_column(String(20), nullable=False)  # nvidia | none
    model_version: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    predicted_category: Mapped[str | None] = mapped_column(String(40))
    confidence: Mapped[float | None] = mapped_column(Float)
    top_predictions: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())

    __table_args__ = (CheckConstraint(f"status IN ({sql_in(PredictionStatus)})", name="valid_status"),)


class EwasteRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ewaste_requests"

    citizen_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recycler_organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=EwasteStatus.REQUESTED.value)
    status_note: Mapped[str | None] = mapped_column(Text)

    address_line: Mapped[str] = mapped_column(String(500), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str | None] = mapped_column(String(120))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)

    preferred_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    preferred_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_weight_kg: Mapped[float | None] = mapped_column(Float)
    received_notes: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list[EwasteItem]] = relationship(back_populates="request", cascade="all, delete-orphan", order_by="EwasteItem.position")
    pickup: Mapped[EwastePickup | None] = relationship(back_populates="request", uselist=False, cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint(f"status IN ({sql_in(EwasteStatus)})", name="valid_status"),
        CheckConstraint("preferred_to > preferred_from", name="window_order"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
        CheckConstraint("received_weight_kg IS NULL OR received_weight_kg >= 0", name="weight_nonnegative"),
    )


Index("ix_ewaste_requests_status", EwasteRequest.status)


class EwasteItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "ewaste_items"

    request_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ewaste_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    photo_file_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("stored_files.id", ondelete="SET NULL"))
    # The AI suggestion and the user's choice are stored separately, always.
    ai_prediction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("ai_prediction_logs.id", ondelete="SET NULL"))
    ai_predicted_category: Mapped[str | None] = mapped_column(String(40))
    ai_confidence: Mapped[float | None] = mapped_column(Float)
    confirmed_category: Mapped[str] = mapped_column(String(40), ForeignKey("ewaste_categories.slug"), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    approx_weight_kg: Mapped[float | None] = mapped_column(Float)
    condition: Mapped[str] = mapped_column(String(16), nullable=False, default=ItemCondition.UNKNOWN.value)

    request: Mapped[EwasteRequest] = relationship(back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("approx_weight_kg IS NULL OR approx_weight_kg > 0", name="weight_positive"),
        CheckConstraint(f"condition IN ({sql_in(ItemCondition)})", name="valid_condition"),
    )


class EwastePickup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ewaste_pickups"

    request_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ewaste_requests.id", ondelete="CASCADE"), nullable=False, unique=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    collector_name: Mapped[str | None] = mapped_column(String(200))
    collector_phone: Mapped[str | None] = mapped_column(String(32))
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    request: Mapped[EwasteRequest] = relationship(back_populates="pickup")
