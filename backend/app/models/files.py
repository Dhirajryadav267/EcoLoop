"""Uploaded files. The bytes live in Supabase Storage; this table tracks who
uploaded what, for which purpose, and whether the server has verified it."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import sql_in


class FilePurpose(StrEnum):
    FOOD_PHOTO = "food_photo"
    EWASTE_PHOTO = "ewaste_photo"
    ORG_DOCUMENT = "org_document"


class FileStatus(StrEnum):
    PENDING = "pending"  # signed upload URL issued, not yet verified
    READY = "ready"  # verified by the server
    REJECTED = "rejected"


class StoredFile(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "stored_files"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    declared_content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(100))  # detected from the bytes
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=FileStatus.PENDING.value)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(f"purpose IN ({sql_in(FilePurpose)})", name="valid_purpose"),
        CheckConstraint(f"status IN ({sql_in(FileStatus)})", name="valid_status"),
    )
