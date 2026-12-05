from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_client, get_current_user, get_onboarded_user, require_roles
from app.db.session import get_db
from app.models.catalog import LABELS, VerificationStatus
from app.models.enums import Role
from app.models.identity import User
from app.models.organization import Organization
from app.schemas.auth import MeResponse
from app.schemas.onboarding import (
    AdminOrganizationOut,
    OrganizationOut,
    OrganizationUpdate,
    VerificationDecision,
    VolunteerDetails,
)
from app.services import geocoding, rate_limit
from app.services import onboarding as onboarding_service
from app.services.auth import Client, to_me
from app.services.serializers import organization_out

router = APIRouter(tags=["organizations"])


@router.get("/meta/options", summary="Option lists for forms (categories, donor types, ...)")
def options() -> dict[str, list[dict[str, str]]]:
    return {group: [{"value": k, "label": v} for k, v in items.items()] for group, items in LABELS.items()}


# --- Own organizations & volunteer details ------------------------------------------
@router.patch("/organizations/{org_id}", response_model=OrganizationOut, summary="Update one of your organizations")
def update_organization(
    org_id: uuid.UUID, body: OrganizationUpdate, user: User = Depends(get_onboarded_user),
    db: Session = Depends(get_db), client: Client = Depends(get_client),
) -> OrganizationOut:
    return organization_out(onboarding_service.update_organization(db, user, org_id, body, client))


@router.put("/profiles/me/volunteer", response_model=MeResponse, summary="Update your volunteer details")
def update_volunteer(
    body: VolunteerDetails, user: User = Depends(get_onboarded_user),
    db: Session = Depends(get_db), client: Client = Depends(get_client),
) -> MeResponse:
    return to_me(onboarding_service.update_volunteer(db, user, body, client))


# --- Address lookup ----------------------------------------------------------------
class GeoResult(BaseModel):
    display_name: str
    latitude: float
    longitude: float
    address_line: str
    city: str
    region: str | None
    postal_code: str | None
    country: str


@router.get("/geo/search", response_model=list[GeoResult], tags=["geo"], summary="Look up an address (OpenStreetMap)")
def geo_search(
    q: str = Query(min_length=3, max_length=200), country: str | None = Query(default=None, pattern=r"^[A-Za-z]{2}$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GeoResult]:
    rate_limit.hit(db, f"geo:user:{user.id}", limit=20, window_seconds=300)
    return [GeoResult(**r) for r in geocoding.search(db, q, country)]


@router.get("/geo/reverse", response_model=GeoResult | None, tags=["geo"], summary="Address for a map position")
def geo_reverse(
    lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> GeoResult | None:
    rate_limit.hit(db, f"geo:user:{user.id}", limit=20, window_seconds=300)
    result = geocoding.reverse(db, lat, lon)
    return GeoResult(**result) if result else None


# --- Admin: partner verification ------------------------------------------------------
def _admin_out(org: Organization) -> AdminOrganizationOut:
    owner = org.owner
    return AdminOrganizationOut(
        **organization_out(org).model_dump(),
        owner_email=owner.email,
        owner_name=owner.profile.full_name if owner.profile else "",
    )


class AdminOrganizationList(BaseModel):
    items: list[AdminOrganizationOut]
    total: int = Field(ge=0)


@router.get("/admin/organizations", response_model=AdminOrganizationList, tags=["admin"])
def admin_list_organizations(
    status: VerificationStatus | None = VerificationStatus.PENDING,
    _admin: User = Depends(require_roles(Role.ADMIN)), db: Session = Depends(get_db),
) -> AdminOrganizationList:
    stmt = select(Organization).options(
        selectinload(Organization.owner).selectinload(User.profile)
    ).order_by(Organization.created_at)
    if status:
        stmt = stmt.where(Organization.verification_status == status.value)
    orgs = db.scalars(stmt.limit(200)).all()
    return AdminOrganizationList(items=[_admin_out(o) for o in orgs], total=len(orgs))


@router.post("/admin/organizations/{org_id}/decision", response_model=OrganizationOut, tags=["admin"])
def admin_decide(
    org_id: uuid.UUID, body: VerificationDecision, admin: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db), client: Client = Depends(get_client),
) -> OrganizationOut:
    return organization_out(onboarding_service.decide_verification(db, admin, org_id, body, client))
