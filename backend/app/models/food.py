"""Food rescue: categories, donations, NGO requests, pickups and impact."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import sql_in


class Diet(StrEnum):
    VEG = "veg"
    NON_VEG = "non_veg"
    VEGAN = "vegan"


class QuantityUnit(StrEnum):
    PLATES = "plates"
    PORTIONS = "portions"
    KG = "kg"
    LITRES = "litres"
    PACKETS = "packets"
    BOXES = "boxes"
    ITEMS = "items"


# Units that count individual servings; the only ones converted to an
# "estimated meals" figure (1 unit = 1 meal). Everything else is reported as-is.
MEAL_UNITS = {QuantityUnit.PLATES, QuantityUnit.PORTIONS}


class StorageMethod(StrEnum):
    ROOM_TEMPERATURE = "room_temperature"
    REFRIGERATED = "refrigerated"
    FROZEN = "frozen"
    HOT_HOLDING = "hot_holding"


class DonationStatus(StrEnum):
    DRAFT = "draft"
    AVAILABLE = "available"
    REQUESTED = "requested"
    ACCEPTED = "accepted"
    PICKUP_ASSIGNED = "pickup_assigned"
    PICKED_UP = "picked_up"
    DELIVERED = "delivered"
    COMPLETED = "completed"
    REJECTED = "rejected"  # removed by an administrator
    CANCELLED = "cancelled"
    EXPIRED = "expired"


OPEN_STATUSES = {DonationStatus.AVAILABLE, DonationStatus.REQUESTED}
# Past the pickup deadline without being picked up => expired.
EXPIRABLE_STATUSES = {DonationStatus.AVAILABLE, DonationStatus.REQUESTED, DonationStatus.ACCEPTED, DonationStatus.PICKUP_ASSIGNED}
TERMINAL_STATUSES = {DonationStatus.COMPLETED, DonationStatus.REJECTED, DonationStatus.CANCELLED, DonationStatus.EXPIRED}


class RequestStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    CANCELLED = "cancelled"  # the donation was cancelled/expired/removed


class FoodCategoryRow(Base):
    """Admin-manageable food categories (slugs match organizations' lists)."""

    __tablename__ = "food_categories"

    slug: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class FoodDonation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "food_donations"

    donor_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="SET NULL"))

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category_slug: Mapped[str] = mapped_column(String(40), ForeignKey("food_categories.slug"), nullable=False)
    diet: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    quantity_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    prepared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    storage_method: Mapped[str] = mapped_column(String(24), nullable=False)
    storage_temperature_c: Mapped[float | None] = mapped_column(Float)
    # As stated by the donor. EcoLoop never computes or certifies food safety.
    safe_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pickup_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    photo_file_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("stored_files.id", ondelete="SET NULL"))

    address_line: Mapped[str] = mapped_column(String(500), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str | None] = mapped_column(String(120))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_notes: Mapped[str | None] = mapped_column(Text)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default=DonationStatus.DRAFT.value)
    status_note: Mapped[str | None] = mapped_column(Text)  # reason for cancellation/removal
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    requests: Mapped[list[FoodRequest]] = relationship(back_populates="donation", order_by="FoodRequest.created_at")
    pickup: Mapped[FoodPickup | None] = relationship(back_populates="donation", uselist=False)

    __table_args__ = (
        CheckConstraint(f"status IN ({sql_in(DonationStatus)})", name="valid_status"),
        CheckConstraint(f"diet IN ({sql_in(Diet)})", name="valid_diet"),
        CheckConstraint(f"quantity_unit IN ({sql_in(QuantityUnit)})", name="valid_unit"),
        CheckConstraint(f"storage_method IN ({sql_in(StorageMethod)})", name="valid_storage"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("pickup_deadline > prepared_at", name="deadline_after_preparation"),
        CheckConstraint("safe_until IS NULL OR safe_until >= pickup_deadline", name="safe_until_after_deadline"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
    )


Index("ix_food_donations_status_deadline", FoodDonation.status, FoodDonation.pickup_deadline)
Index("ix_food_donations_lat_lon", FoodDonation.latitude, FoodDonation.longitude)


class FoodRequest(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "food_requests"

    donation_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("food_donations.id", ondelete="CASCADE"), nullable=False, index=True)
    ngo_organization_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=RequestStatus.PENDING.value)
    decision_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    donation: Mapped[FoodDonation] = relationship(back_populates="requests")

    __table_args__ = (
        # One request per NGO per donation; a withdrawn request is reopened, not duplicated.
        UniqueConstraint("donation_id", "ngo_organization_id"),
        CheckConstraint(f"status IN ({sql_in(RequestStatus)})", name="valid_status"),
    )


class FoodPickup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Who is collecting an accepted donation, and when each step happened."""

    __tablename__ = "food_pickups"

    donation_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("food_donations.id", ondelete="CASCADE"), nullable=False, unique=True)
    request_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("food_requests.id", ondelete="CASCADE"), nullable=False)
    assignee_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    donation: Mapped[FoodDonation] = relationship(back_populates="pickup")


class ImpactRecord(UUIDPrimaryKeyMixin, Base):
    """One row per completed donation / collection: the basis for analytics."""

    __tablename__ = "impact_records"

    module: Mapped[str] = mapped_column(String(16), nullable=False)  # food | ewaste
    source_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    donor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    category_slug: Mapped[str | None] = mapped_column(String(40))
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    # Only for serving units (plates, portions); null otherwise. Labelled "estimated".
    estimated_meals: Mapped[float | None] = mapped_column(Float)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("module", "source_id"),
        CheckConstraint("module IN ('food', 'ewaste')", name="valid_module"),
    )
