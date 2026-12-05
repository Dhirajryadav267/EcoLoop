from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.identity import User
from app.models.notification import Notification
from app.services import notifications as svc
from app.services import rate_limit

router = APIRouter(tags=["notifications"])


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str | None
    link: str | None
    created_at: datetime
    read: bool


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread: int


def _unread(db: Session, user: User) -> int:
    return int(db.scalar(select(func.count()).select_from(Notification)
                         .where(Notification.user_id == user.id, Notification.read_at.is_(None))) or 0)


@router.get("/notifications", response_model=NotificationList)
def list_notifications(unread_only: bool = False, limit: int = Query(default=30, ge=1, le=100),
                       category: Literal["activity", "reviews", "account"] | None = Query(
                           default=None, description="activity: donations, collections and pickups; reviews: ratings; account: account and admin"),
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> NotificationList:
    stmt = select(Notification).where(Notification.user_id == user.id)
    if category == "reviews":
        stmt = stmt.where(Notification.kind.like("review.%"))
    elif category == "activity":
        stmt = stmt.where(or_(Notification.kind.like("food.%"), Notification.kind.like("ewaste.%")))
    elif category == "account":
        stmt = stmt.where(~Notification.kind.like("review.%"), ~Notification.kind.like("food.%"), ~Notification.kind.like("ewaste.%"))
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit)).all()
    return NotificationList(
        items=[NotificationOut(id=n.id, kind=n.kind, title=n.title, body=n.body, link=n.link, created_at=n.created_at,
                               read=n.read_at is not None) for n in rows],
        unread=_unread(db, user),
    )


@router.get("/notifications/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, int]:
    return {"unread": _unread(db, user)}


@router.post("/notifications/{notification_id}/read")
def mark_read(notification_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, int]:
    if svc.mark_read(db, user, notification_id) == 0 and db.get(Notification, notification_id) is None:
        raise AppError(404, "not_found", "Notification not found.")
    return {"unread": _unread(db, user)}


@router.post("/notifications/read-all")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, int]:
    svc.mark_read(db, user, None)
    return {"unread": 0}


class RouteOut(BaseModel):
    distance_km: float
    duration_minutes: float
    source: str = "osrm"
    note: str = "Estimated by the routing service for driving; actual travel time varies."


@router.get("/geo/route", response_model=RouteOut, tags=["geo"], summary="Driving route via OSRM (only if OSRM_URL is configured)")
def route(from_lat: float = Query(ge=-90, le=90), from_lon: float = Query(ge=-180, le=180),
          to_lat: float = Query(ge=-90, le=90), to_lon: float = Query(ge=-180, le=180),
          user: User = Depends(get_current_user), db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings)) -> RouteOut:
    if not settings.OSRM_URL:
        raise AppError(503, "routing_unavailable", "Routing isn't configured. Distances shown are straight-line.")
    rate_limit.hit(db, f"route:user:{user.id}", limit=60, window_seconds=3600)
    url = f"{settings.OSRM_URL.rstrip('/')}/route/v1/driving/{from_lon},{from_lat};{to_lon},{to_lat}"
    try:
        res = httpx.get(url, params={"overview": "false"}, timeout=8)
        data = res.json()
        best = data["routes"][0]
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        raise AppError(502, "routing_failed", "The routing service didn't return a route.") from exc
    return RouteOut(distance_km=round(best["distance"] / 1000, 1), duration_minutes=round(best["duration"] / 60))
