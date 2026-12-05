""""Live near you": the community feed, as a list and a map.

Every signed-in role sees every open post:

- food:     open donations, with photos.
- ewaste:   active e-waste collection requests, with the item photo.
- partners: verified NGOs and recyclers (business addresses).

Privacy is kept by *how much* is shown, not by hiding posts: other people
see an approximate area (about 1 km), the first name of the poster and no
contact details. The exact address, contacts and actions open up only for
the people taking part (the poster, the assigned NGO/recycler, admins).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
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
from app.models.identity import Profile, Role, User
from app.models.organization import Organization
from app.services import food as food_service
from app.services import reviews as review_service
from app.services import uploads
from app.services.geo import approximate, bounding_box, haversine_km

router = APIRouter(prefix="/feed", tags=["feed"])

Kind = Literal["food", "ewaste", "partners"]
ACTIVE_EWASTE = [s.value for s in EwasteStatus if s not in (EwasteStatus.COMPLETED, EwasteStatus.CANCELLED)]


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
    author: str | None = None
    rating: float | None = Field(default=None, description="Average review rating of the donor (food) or the NGO")
    rating_count: int = 0


class Feed(BaseModel):
    origin: tuple[float, float]
    radius_km: float | None  # None = everywhere
    items: list[FeedItem]


def _first_names(db: Session, user_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not user_ids:
        return {}
    rows = db.execute(select(Profile.user_id, Profile.full_name).where(Profile.user_id.in_(user_ids))).all()
    return {uid: (name.split()[0] if name and name.split() else "A member") for uid, name in rows}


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
           everywhere: bool = Query(default=False, description="Ignore distance and show the latest posts anywhere"),
           user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> Feed:
    food_service.expire_due(db)
    lat, lon = _origin(user)
    if everywhere:
        radius_km = 40_000.0  # larger than any distance on Earth
        lat0, lat1, lon0, lon1 = -90.0, 90.0, -180.0, 180.0
    else:
        lat0, lat1, lon0, lon1 = bounding_box(lat, lon, radius_km)
    is_admin = Role.ADMIN in user.role_set
    authors: dict[uuid.UUID, str] = {}
    org_names: dict[uuid.UUID, str] = {}
    items: list[FeedItem] = []
    photos: dict[uuid.UUID, StoredFile] = {}

    def dist(a: float, b: float) -> float:
        return round(haversine_km(lat, lon, a, b), 1)

    if "food" in kinds:
        cats = {r.slug: r.label for r in db.scalars(select(FoodCategoryRow))}
        rows = db.scalars(select(FoodDonation).where(
            FoodDonation.status.in_([s.value for s in OPEN_STATUSES]), FoodDonation.pickup_deadline > utcnow(),
            FoodDonation.latitude.between(lat0, lat1), FoodDonation.longitude.between(lon0, lon1),
        ).order_by(FoodDonation.published_at.desc() if everywhere else FoodDonation.pickup_deadline).limit(60)).all()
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
                author=str(d.organization_id or d.donor_user_id),  # resolved to a display name below
            ))
            if d.organization_id:
                org_names[d.organization_id] = ""
            else:
                authors[d.donor_user_id] = ""

    if "ewaste" in kinds:
        labels = {r.slug: r.label for r in db.scalars(select(EwasteCategoryRow))}
        recycler_ids = [o.id for o in user.organizations if o.kind == OrganizationKind.RECYCLER.value
                        and o.verification_status == VerificationStatus.VERIFIED.value]
        nearby_area = EwasteRequest.latitude.between(lat0, lat1) & EwasteRequest.longitude.between(lon0, lon1)
        mine_or_assigned = EwasteRequest.citizen_user_id == user.id
        if recycler_ids:
            mine_or_assigned = mine_or_assigned | EwasteRequest.recycler_organization_id.in_(recycler_ids)
        reqs = db.scalars(select(EwasteRequest).where(mine_or_assigned | nearby_area, EwasteRequest.status.in_(ACTIVE_EWASTE))
                          .options(selectinload(EwasteRequest.items)).order_by(EwasteRequest.created_at.desc()).limit(60)).all()
        for r in reqs:
            own = r.citizen_user_id == user.id
            assigned = r.recycler_organization_id is not None and r.recycler_organization_id in recycler_ids
            if not own and not assigned and haversine_km(lat, lon, r.latitude, r.longitude) > radius_km:
                continue
            # Exact address only for the owner, admins, and a recycler that has accepted the job.
            exact = own or is_admin or (assigned and r.status != EwasteStatus.MATCHED.value)
            can_open = own or assigned or is_admin
            first = r.items[0] if r.items else None
            if first and first.photo_file_id:
                f = db.get(StoredFile, first.photo_file_id)
                if f is not None:
                    photos[first.photo_file_id] = f
            what = ", ".join(f"{it.quantity} × {labels.get(it.confirmed_category, it.confirmed_category)}" for it in r.items[:3])
            note = "your request" if own else "assigned to you" if assigned else "for recycling"
            items.append(FeedItem(
                kind="ewaste", id=r.id, title=what or "E-waste collection",
                subtitle=f"{r.city} · {note}",
                image_url=str(first.photo_file_id) if first and first.photo_file_id else None,
                latitude=r.latitude if exact else approximate(r.latitude), longitude=r.longitude if exact else approximate(r.longitude),
                approximate=not exact, distance_km=dist(r.latitude, r.longitude), status=r.status,
                link=f"/ewaste/requests/{r.id}" if can_open else None, mine=own, created_at=r.created_at,
                author=str(r.citizen_user_id),
            ))
            authors[r.citizen_user_id] = ""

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

    # Display names: an organization's name, otherwise the poster's first name only.
    names = _first_names(db, set(authors))
    if org_names:
        names.update({o.id: o.name for o in db.scalars(select(Organization).where(Organization.id.in_(org_names)))})
    for it in items:
        if it.author is not None:
            it.author = "You" if it.mine else names.get(uuid.UUID(it.author), "A member")

    # Ratings: donors (on food posts) and NGOs, in two grouped queries.
    donor_of: dict[uuid.UUID, uuid.UUID] = {}
    ngo_ids: list[uuid.UUID] = []
    for it in items:
        if it.kind in ("ngo", "recycler"):
            ngo_ids.append(it.id)
    if "food" in kinds:
        donor_of = {d_id: u_id for d_id, u_id in db.execute(select(FoodDonation.id, FoodDonation.donor_user_id).where(
            FoodDonation.id.in_([it.id for it in items if it.kind == "food"])))}
    rated = review_service.briefs(db, user_ids=list(set(donor_of.values())), org_ids=ngo_ids, context="food")
    for it in items:
        key = donor_of.get(it.id) if it.kind == "food" else it.id if it.kind in ("ngo", "recycler") else None
        b = rated.get(key) if key else None
        if b is not None:
            it.rating, it.rating_count = b.average, b.count

    # One storage request signs every photo in the feed.
    signed = uploads.view_urls(list(photos.values()))
    for it in items:
        if it.image_url:
            it.image_url = signed.get(uuid.UUID(it.image_url))
    order = {"food": 0, "ewaste": 1, "ngo": 2, "recycler": 2}
    if everywhere:
        items.sort(key=lambda i: (order[i.kind] == 2, -(i.created_at.timestamp() if i.created_at else 0)))
    else:
        items.sort(key=lambda i: (not i.mine, order[i.kind], i.distance_km or 0))
    return Feed(origin=(lat, lon), radius_km=None if everywhere else radius_km, items=items)
