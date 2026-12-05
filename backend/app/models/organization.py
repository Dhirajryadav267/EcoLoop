"""Organizations (NGOs, recyclers, food businesses), volunteer details and
the geocoding cache."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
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
from app.models.catalog import DonorType, OrganizationKind, VehicleType, VerificationStatus
from app.models.enums import sql_in

if TYPE_CHECKING:
    from app.models.identity import User


class Organization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organizations"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    business_type: Mapped[str | None] = mapped_column(String(32))  # food businesses only
    registration_number: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    contact_email: Mapped[str | None] = mapped_column(String(320))
    website: Mapped[str | None] = mapped_column(String(500))

    address_line: Mapped[str] = mapped_column(String(500), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str | None] = mapped_column(String(120))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)

    service_radius_km: Mapped[float | None] = mapped_column(Float)
    daily_meal_capacity: Mapped[int | None] = mapped_column(Integer)  # NGOs
    monthly_capacity_kg: Mapped[float | None] = mapped_column(Float)  # recyclers
    accepted_food_categories: Mapped[list[str] | None] = mapped_column(JSON)
    accepted_ewaste_categories: Mapped[list[str] | None] = mapped_column(JSON)

    verification_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=VerificationStatus.PENDING.value
    )
    verification_note: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))

    owner: Mapped["User"] = relationship(foreign_keys=[owner_user_id], viewonly=True)

    __table_args__ = (
        UniqueConstraint("owner_user_id", "kind"),
        CheckConstraint(f"kind IN ({sql_in(OrganizationKind)})", name="valid_kind"),
        CheckConstraint(f"verification_status IN ({sql_in(VerificationStatus)})", name="valid_status"),
        CheckConstraint(
            f"business_type IS NULL OR business_type IN ({sql_in(DonorType)})", name="valid_business_type"
        ),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
        CheckConstraint("service_radius_km IS NULL OR service_radius_km > 0", name="radius_positive"),
        CheckConstraint("daily_meal_capacity IS NULL OR daily_meal_capacity > 0", name="meal_capacity_positive"),
        CheckConstraint("monthly_capacity_kg IS NULL OR monthly_capacity_kg > 0", name="kg_capacity_positive"),
    )


Index("ix_organizations_kind_status", Organization.kind, Organization.verification_status)


class VolunteerProfile(TimestampMixin, Base):
    __tablename__ = "volunteer_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    vehicle_type: Mapped[str] = mapped_column(String(16), nullable=False)
    availability_days: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    service_radius_km: Mapped[float] = mapped_column(Float, nullable=False)

    __table_args__ = (
        CheckConstraint(f"vehicle_type IN ({sql_in(VehicleType)})", name="valid_vehicle"),
        CheckConstraint("service_radius_km > 0", name="radius_positive"),
    )


class GeocodeCache(Base):
    """Cached Nominatim responses (their usage policy asks clients to cache)."""

    __tablename__ = "geocode_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256 of the normalised query
    response: Mapped[Any] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
