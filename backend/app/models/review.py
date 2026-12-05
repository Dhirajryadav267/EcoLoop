"""Ratings and reviews between food donors and NGOs.

After a donation is completed, each side may review the other once:
the donor reviews the NGO that collected the food (an organization), and
the NGO reviews the donor (a user). Admins can hide abusive reviews; hidden
reviews no longer count towards averages.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin, utcnow

REVIEWER_ROLES = ("donor", "ngo")


class Review(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "reviews"

    donation_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("food_donations.id", ondelete="CASCADE"), nullable=False)
    reviewer_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    reviewer_role: Mapped[str] = mapped_column(String(8), nullable=False)  # donor | ngo
    # Exactly one subject: the donor (a user) or the NGO (an organization).
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    subject_organization_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_reason: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        UniqueConstraint("donation_id", "reviewer_role"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        CheckConstraint("reviewer_role IN ('donor', 'ngo')", name="valid_reviewer_role"),
        CheckConstraint("(subject_user_id IS NULL) <> (subject_organization_id IS NULL)", name="one_subject"),
    )


Index("ix_reviews_subject_user", Review.subject_user_id, Review.created_at)
Index("ix_reviews_subject_org", Review.subject_organization_id, Review.created_at)
