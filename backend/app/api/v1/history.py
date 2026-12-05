"""History of donations and collections the signed-in user took part in."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_onboarded_user
from app.db.session import get_db
from app.models.identity import User
from app.services import history as svc

router = APIRouter(tags=["history"])


class Involved(BaseModel):
    label: str = Field(description='e.g. "Donated by", "Received by", "Collected by", "Recycler"')
    name: str


class HistoryEntry(BaseModel):
    kind: Literal["food", "ewaste"]
    id: uuid.UUID
    title: str
    subtitle: str
    status: str
    your_role: Literal["donor", "ngo", "collector", "citizen", "recycler"]
    people: list[Involved]
    image_url: str | None
    link: str
    date: datetime
    picked_up_at: datetime | None
    delivered_at: datetime | None
    completed: bool
    reviewed: bool
    can_rate: bool


class HistoryOut(BaseModel):
    items: list[HistoryEntry]


@router.get("/history", response_model=HistoryOut,
            summary="Your donations, received donations, pickups and e-waste collections, with who was involved")
def my_history(kind: Literal["food", "ewaste"] | None = None, limit: int = Query(default=100, ge=1, le=200),
               user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> HistoryOut:
    rows = svc.history(db, user, kind=kind, limit=limit)
    return HistoryOut(items=[HistoryEntry(
        kind=e.kind, id=e.id, title=e.title, subtitle=e.subtitle, status=e.status, your_role=e.your_role,
        people=[Involved(**p) for p in e.people], image_url=e.image_url, link=e.link, date=e.date,
        picked_up_at=e.picked_up_at, delivered_at=e.delivered_at, completed=e.completed, reviewed=e.reviewed, can_rate=e.can_rate,
    ) for e in rows])
