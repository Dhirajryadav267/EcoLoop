""""Live near you": one list (and map) of what's happening around the user.

- food:     open donations nearby, with photos; approximate location for
            anyone but the donor (only verified NGOs can request them).
- ewaste:   the citizen's own collections; for verified recyclers, the ones
            assigned to them plus open, unassigned requests nearby (approximate
            location); admins see every active request nearby. Other citizens
            never see someone else's e-waste (photos are often taken at home).
- partners: verified NGOs and recyclers nearby (business addresses).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_onboarded_user
from app.core.errors import AppError
from app.core.security import utcnow
from app.db.session import get_db
from app.models.catalog import OrganizationKind, VerificationStatus
from app.models.ewaste import EwasteCategoryRow, EwasteRequest, EwasteStatus
from app.models.files import StoredFile
from app.models.food import OPEN_STATUSES, FoodCategoryRow, FoodDonation
from app.models.identity import Role, User
from app.models.organization import Organization
from app.services import food as food_service
from app.services import uploads
from app.services.geo import approximate, bounding_box, haversine_km

router = APIRouter(prefix="/feed", tags=["feed"])

Kind = Literal["food", "ewaste", "partners"]
ACTIVE_EWASTE = [s.value for s in EwasteStatus if s not in (EwasteStatus.COMPLETED, EwasteStatus.CANCELLED)]
# Requests no recycler has taken yet; nearby verified recyclers may see these.
UNASSIGNED_EWASTE = [EwasteStatus.REQUESTED.value, EwasteStatus.AI_CLASSIFIED.value, EwasteStatus.USER_CONFIRMED.value]


class FeedItem(BaseModel):
    kind: Literal["food", "ewaste", "ngo", "recycler"]
    id: uuid.UUID
    title: str
    subtitle: str
    image_url: str | None
    latitude: float
    longitude: float
    approximate: bool
    distance_km: float | None
    status: str | None
    link: str | None
    mine: bool
    created_at: datetime | None
    deadline: datetime | None = None


class Feed(BaseModel):
    origin: tuple[float, float]
    radius_km: float
    items: list[FeedItem]


def _origin(user: User) -> tuple[float, float]:
    for kind in (OrganizationKind.NGO.value, OrganizationKind.RECYCLER.value):
        org = next((o for o in user.organizations if o.kind == kind), None)
        if org is not None:
            return org.latitude, org.longitude
    p = user.profile
    if p is None or p.latitude is None or p.longitude is None:
        raise AppError(422, "location_required", "Add your location in Account to see what's near you.")
    return p.latitude, p.longitude


@router.get("/nearby", response_model=Feed, summary="Donations, collections and partners near you")
def nearby(kinds: list[Kind] = Query(default=["food", "ewaste", "partners"]),
           radius_km: float = Query(default=25, gt=0, le=200),
           user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> Feed:
    food_service.expire_due(db)
    lat, lon = _origin(user)
    lat0, lat1, lon0, lon1 = bounding_box(lat, lon, radius_km)
    items: list[FeedItem] = []
    photos: dict[uuid.UUID, StoredFile] = {}

    def dist(a: float, b: float) -> float:
        return round(haversine_km(lat, lon, a, b), 1)

    if "food" in kinds:
        cats = {r.slug: r.label for r in db.scalars(select(FoodCategoryRow))}
        rows = db.scalars(select(FoodDonation).where(
            FoodDonation.status.in_([s.value for s in OPEN_STATUSES]), FoodDonation.pickup_deadline > utcnow(),
            FoodDonation.latitude.between(lat0, lat1), FoodDonation.longitude.between(lon0, lon1),
        ).order_by(FoodDonation.pickup_deadline).limit(60)).all()
        mine = db.scalars(select(FoodDonation).where(
            FoodDonation.donor_user_id == user.id,
            FoodDonation.status.notin_(["completed", "cancelled", "expired", "rejected"]),
        ).limit(30)).all()
        seen: set[uuid.UUID] = set()
        for d in [*mine, *rows]:
            if d.id in seen:
                continue
            seen.add(d.id)
            own = d.donor_user_id == user.id
            if not own and haversine_km(lat, lon, d.latitude, d.longitude) > radius_km:
                continue
            if d.photo_file_id:
                f = db.get(StoredFile, d.photo_file_id)
                if f is not None:
                    photos[d.photo_file_id] = f
            items.append(FeedItem(
                kind="food", id=d.id, title=d.title,
                subtitle=f"{d.quantity:g} {d.quantity_unit} · {cats.get(d.category_slug, d.category_slug)} · {d.city}",
                image_url=str(d.photo_file_id) if d.photo_file_id else None,  # replaced with a signed URL below
                latitude=d.latitude if own else approximate(d.latitude), longitude=d.longitude if own else approximate(d.longitude),
                approximate=not own, distance_km=dist(d.latitude, d.longitude), status=d.status,
                link=f"/food/donations/{d.id}", mine=own, created_at=d.published_at or d.created_at, deadline=d.pickup_deadline,
            ))

    if "ewaste" in kinds:
        labels = {r.slug: r.label for r in db.scalars(select(EwasteCategoryRow))}
        recycler_ids = [o.id for o in user.organizations if o.kind == OrganizationKind.RECYCLER.value
                        and o.verification_status == VerificationStatus.VERIFIED.value]
        is_admin = Role.ADMIN in user.role_set
        nearby_area = (EwasteRequest.latitude.between(lat0, lat1) & EwasteRequest.longitude.between(lon0, lon1))
        cond = EwasteRequest.citizen_user_id == user.id
        if recycler_ids:
            cond = (cond | EwasteRequest.recycler_organization_id.in_(recycler_ids)
                    | (EwasteRequest.recycler_organization_id.is_(None) & EwasteRequest.status.in_(UNASSIGNED_EWASTE) & nearby_area))
        if is_admin:
            cond = cond | nearby_area
        reqs = db.scalars(select(EwasteRequest).where(cond, EwasteRequest.status.in_(ACTIVE_EWASTE))
                          .options(selectinload(EwasteRequest.items)).order_by(EwasteRequest.created_at.desc()).limit(60)).all()
        for r in reqs:
            own = r.citizen_user_id == user.id
            assigned = r.recycler_organization_id is not None and r.recycler_organization_id in recycler_ids
            if not own and not assigned and haversine_km(lat, lon, r.latitude, r.longitude) > radius_km:
                continue
            # Exact address only for the owner, admins, and a recycler that has accepted the job.
            exact = own or is_admin or (assigned and r.status != EwasteStatus.MATCHED.value)
            can_open = own or assigned or is_admin
            who = "your request" if own else "assigned to you" if assigned else "open request" if not is_admin else "citizen request"
            first = r.items[0] if r.items else None
            if first and first.photo_file_id:
                f = db.get(StoredFile, first.photo_file_id)
                if f is not None:
                    photos[first.photo_file_id] = f
            what = ", ".join(f"{it.quantity} × {labels.get(it.confirmed_category, it.confirmed_category)}" for it in r.items[:3])
            items.append(FeedItem(
                kind="ewaste", id=r.id, title=what or "E-waste collection",
                subtitle=f"{r.city} · {who}",
                image_url=str(first.photo_file_id) if first and first.photo_file_id else None,
                latitude=r.latitude if exact else approximate(r.latitude), longitude=r.longitude if exact else approximate(r.longitude),
                approximate=not exact, distance_km=dist(r.latitude, r.longitude), status=r.status,
                link=f"/ewaste/requests/{r.id}" if can_open else None, mine=own, created_at=r.created_at,
            ))

    if "partners" in kinds:
        orgs = db.scalars(select(Organization).where(
            Organization.kind.in_([OrganizationKind.NGO.value, OrganizationKind.RECYCLER.value]),
            Organization.verification_status == VerificationStatus.VERIFIED.value,
            Organization.latitude.between(lat0, lat1), Organization.longitude.between(lon0, lon1),
        ).limit(100)).all()
        for o in orgs:
            d_km = dist(o.latitude, o.longitude)
            if d_km > radius_km:
                continue
            what = (f"Serves {o.service_radius_km:g} km · {o.daily_meal_capacity} meals/day" if o.kind == "ngo"
                    else f"Collects within {o.service_radius_km:g} km")
            items.append(FeedItem(kind="ngo" if o.kind == "ngo" else "recycler", id=o.id, title=o.name,
                                  subtitle=f"{what} · {o.city}", image_url=None, latitude=o.latitude, longitude=o.longitude,
                                  approximate=False, distance_km=d_km, status=None, link=None,
                                  mine=o.owner_user_id == user.id, created_at=None))

    # One storage request signs every photo in the feed.
    signed = uploads.view_urls(list(photos.values()))
    for it in items:
        if it.image_url:
            it.image_url = signed.get(uuid.UUID(it.image_url))
    order = {"food": 0, "ewaste": 1, "ngo": 2, "recycler": 2}
    items.sort(key=lambda i: (not i.mine, order[i.kind], i.distance_km or 0))
    return Feed(origin=(lat, lon), radius_km=radius_km, items=items)
