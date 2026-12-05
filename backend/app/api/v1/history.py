"""History of donations and collections the signed-in user took part in."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_onboarded_user, require_roles
from app.db.session import get_db
from app.core.errors import AppError
from app.models.identity import Role, User
from app.services import history as svc

router = APIRouter(tags=["history"])


class Involved(BaseModel):
    label: str = Field(description='e.g. "Donated by", "Received by", "Collected by", "Recycler"')
    name: str


class GivenRating(BaseModel):
    by: str = Field(description="Donor, NGO, Requester or Recycler")
    rating: int
    hidden: bool


class HistoryEntry(BaseModel):
    kind: Literal["food", "ewaste"]
    id: uuid.UUID
    title: str
    subtitle: str
    status: str
    your_role: Literal["donor", "ngo", "collector", "citizen", "recycler"] | None = Field(
        description="Your part in it; empty in the platform-wide admin list")
    people: list[Involved]
    image_url: str | None
    link: str
    date: datetime
    picked_up_at: datetime | None
    delivered_at: datetime | None
    completed: bool
    reviewed: bool
    can_rate: bool
    ratings: list[GivenRating] = Field(default_factory=list, description="Ratings each side gave (admin lists only)")


class HistoryOut(BaseModel):
    items: list[HistoryEntry]


def _out(rows: list[svc.Entry]) -> HistoryOut:
    return HistoryOut(items=[HistoryEntry(
        kind=e.kind, id=e.id, title=e.title, subtitle=e.subtitle, status=e.status, your_role=e.your_role,
        people=[Involved(**p) for p in e.people], image_url=e.image_url, link=e.link, date=e.date,
        picked_up_at=e.picked_up_at, delivered_at=e.delivered_at, completed=e.completed, reviewed=e.reviewed,
        can_rate=e.can_rate, ratings=[GivenRating(**r) for r in getattr(e, "ratings", [])],
    ) for e in rows])


@router.get("/history", response_model=HistoryOut,
            summary="Your donations, received donations, pickups and e-waste collections, with who was involved")
def my_history(kind: Literal["food", "ewaste"] | None = None, limit: int = Query(default=100, ge=1, le=200),
               user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> HistoryOut:
    return _out(svc.history(db, user, kind=kind, limit=limit))


@router.get("/admin/history", response_model=HistoryOut,
            summary="Every donation and collection: who donated, received, collected or recycled it, and the ratings given (admin)")
def platform_history(kind: Literal["food", "ewaste"] | None = None, completed: bool = False,
                     limit: int = Query(default=100, ge=1, le=200),
                     _admin: User = Depends(require_roles(Role.ADMIN)), db: Session = Depends(get_db)) -> HistoryOut:
    return _out(svc.platform(db, kind=kind, completed_only=completed, limit=limit))


@router.get("/admin/users/{user_id}/history", response_model=HistoryOut, summary="One person's history (admin)")
def user_history(user_id: uuid.UUID, kind: Literal["food", "ewaste"] | None = None, limit: int = Query(default=100, ge=1, le=200),
                 _admin: User = Depends(require_roles(Role.ADMIN)), db: Session = Depends(get_db)) -> HistoryOut:
    target = db.get(User, user_id)
    if target is None:
        raise AppError(404, "not_found", "Not found.")
    return _out(svc.history(db, target, kind=kind, limit=limit))
