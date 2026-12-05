from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_onboarded_user, require_roles
from app.db.session import get_db
from app.models.enums import Role
from app.models.food import DonationStatus, FoodCategoryRow
from app.models.identity import User
from app.schemas.food import (
    AssignPickup,
    CancelRequest,
    DecisionNote,
    DonationCreate,
    DonationList,
    DonationOut,
    DonationUpdate,
    FoodRequestCreate,
    FoodSummary,
    MatchOut,
    ReasonRequired,
    RequestOut,
    UploadOut,
    UploadStart,
    UploadTicketOut,
    VolunteerCandidate,
)
from app.services import food as food_service
from app.services import uploads
from app.services.auth import Client

router = APIRouter(tags=["food"])


class CategoryOut(BaseModel):
    slug: str
    label: str


def _detail(db: Session, user: User, donation_id: uuid.UUID) -> DonationOut:
    d, viewer = food_service.get_visible(db, user, donation_id)
    return food_service.to_out(db, d, viewer)


# --- Uploads ----------------------------------------------------------------------------
@router.post("/uploads", response_model=UploadTicketOut, status_code=status.HTTP_201_CREATED, tags=["uploads"],
             summary="Get a signed URL to upload a file directly to storage")
def start_upload(body: UploadStart, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db),
                 client: Client = Depends(get_client)) -> UploadTicketOut:
    ticket = uploads.start_upload(db, user, body.purpose, body.content_type, body.size_bytes, client.ip)
    return UploadTicketOut(file_id=ticket.file.id, upload_url=ticket.upload_url, expires_in_minutes=uploads.UPLOAD_URL_MINUTES)


@router.post("/uploads/{file_id}/complete", response_model=UploadOut, tags=["uploads"],
             summary="Verify an uploaded file (type, size, dimensions)")
def complete_upload(file_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db),
                    client: Client = Depends(get_client)) -> UploadOut:
    f = uploads.complete_upload(db, user, file_id, client.ip)
    return UploadOut(file_id=f.id, status=f.status, content_type=f.content_type, width=f.width, height=f.height,
                     url=uploads.view_url(f))


# --- Catalogue & analytics -----------------------------------------------------------------
@router.get("/food/categories", response_model=list[CategoryOut])
def categories(db: Session = Depends(get_db)) -> list[CategoryOut]:
    rows = db.scalars(select(FoodCategoryRow).where(FoodCategoryRow.is_active.is_(True)).order_by(FoodCategoryRow.sort_order)).all()
    return [CategoryOut(slug=r.slug, label=r.label) for r in rows]


@router.get("/analytics/food/summary", response_model=FoodSummary, tags=["analytics"],
            summary="Platform-wide food rescue figures, computed from records")
def food_summary(db: Session = Depends(get_db)) -> FoodSummary:
    food_service.expire_due(db)
    return food_service.summary(db)


@router.get("/food/impact/mine", response_model=FoodSummary, summary="Your own donation figures")
def my_impact(user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> FoodSummary:
    food_service.expire_due(db)
    return food_service.summary(db, donor_id=user.id)


# --- Donor ----------------------------------------------------------------------------------
@router.post("/food/donations", response_model=DonationOut, status_code=status.HTTP_201_CREATED)
def create_donation(body: DonationCreate, user: User = Depends(require_roles(Role.FOOD_DONOR)),
                    db: Session = Depends(get_db), client: Client = Depends(get_client)) -> DonationOut:
    d = food_service.create(db, user, body, body.publish, client)
    return _detail(db, user, d.id)


@router.get("/food/donations/mine", response_model=DonationList)
def my_donations(status_filter: list[DonationStatus] | None = Query(default=None, alias="status"),
                 user: User = Depends(require_roles(Role.FOOD_DONOR)), db: Session = Depends(get_db)) -> DonationList:
    food_service.expire_due(db)
    rows = food_service.my_donations(db, user, status_filter)
    viewer = food_service.Viewer(user, "donor", None)
    items = [food_service.to_out(db, d, viewer, detail=False) for d in rows]
    for item, d in zip(items, rows, strict=True):
        item.requests = [food_service._request_out(db, r, d, include_contact=False) for r in d.requests]  # counts for the list
    return DonationList(items=items, total=len(items))


@router.get("/food/donations/{donation_id}", response_model=DonationOut)
def get_donation(donation_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> DonationOut:
    food_service.expire_due(db)
    return _detail(db, user, donation_id)


@router.put("/food/donations/{donation_id}", response_model=DonationOut)
def update_donation(donation_id: uuid.UUID, body: DonationUpdate, user: User = Depends(require_roles(Role.FOOD_DONOR)),
                    db: Session = Depends(get_db), client: Client = Depends(get_client)) -> DonationOut:
    food_service.expire_due(db)
    food_service.update_donation(db, user, donation_id, body, client)
    return _detail(db, user, donation_id)


@router.post("/food/donations/{donation_id}/publish", response_model=DonationOut)
def publish(donation_id: uuid.UUID, user: User = Depends(require_roles(Role.FOOD_DONOR)), db: Session = Depends(get_db),
            client: Client = Depends(get_client)) -> DonationOut:
    food_service.publish(db, user, donation_id, client)
    return _detail(db, user, donation_id)


@router.post("/food/donations/{donation_id}/cancel", response_model=DonationOut)
def cancel(donation_id: uuid.UUID, body: CancelRequest, user: User = Depends(require_roles(Role.FOOD_DONOR)),
           db: Session = Depends(get_db), client: Client = Depends(get_client)) -> DonationOut:
    food_service.expire_due(db)
    food_service.cancel(db, user, donation_id, body.reason, client)
    return _detail(db, user, donation_id)


@router.get("/food/donations/{donation_id}/matches", response_model=list[MatchOut],
            summary="Recommended NGOs, with the reasons for each")
def matches(donation_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> list[MatchOut]:
    return food_service.matches(db, user, donation_id)


@router.post("/food/requests/{request_id}/accept", response_model=DonationOut)
def accept(request_id: uuid.UUID, body: DecisionNote, user: User = Depends(require_roles(Role.FOOD_DONOR)),
           db: Session = Depends(get_db), client: Client = Depends(get_client)) -> DonationOut:
    food_service.expire_due(db)
    d = food_service.accept_request(db, user, request_id, body.note, client)
    return _detail(db, user, d.id)


@router.post("/food/requests/{request_id}/reject", response_model=DonationOut)
def reject(request_id: uuid.UUID, body: DecisionNote, user: User = Depends(require_roles(Role.FOOD_DONOR)),
           db: Session = Depends(get_db), client: Client = Depends(get_client)) -> DonationOut:
    d = food_service.reject_request(db, user, request_id, body.note, client)
    return _detail(db, user, d.id)


# --- NGO -------------------------------------------------------------------------------------
@router.get("/food/discover", response_model=DonationList, summary="Available donations near your NGO (verified NGOs)")
def discover(
    lat: float | None = Query(default=None, ge=-90, le=90), lon: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float | None = Query(default=None, gt=0, le=200), category: str | None = None,
    diet: str | None = None, min_quantity: float | None = Query(default=None, gt=0),
    deadline_within_hours: float | None = Query(default=None, gt=0, le=168),
    sort: str = Query(default="distance", pattern="^(distance|deadline|newest)$"),
    user: User = Depends(require_roles(Role.NGO)), db: Session = Depends(get_db),
) -> DonationList:
    food_service.expire_due(db)
    rows, origin, org = food_service.discover(db, user, lat, lon, radius_km, category, diet, min_quantity, deadline_within_hours, sort)
    viewer = food_service.Viewer(user, "public", org)
    items = []
    for d in rows:
        item = food_service.to_out(db, d, viewer, distance_from=origin, detail=False)
        mine = next((r for r in d.requests if r.ngo_organization_id == org.id), None)
        item.my_request = food_service._request_out(db, mine, d, include_contact=False) if mine else None
        item.can_request = mine is None or mine.status == "withdrawn"
        items.append(item)
    return DonationList(items=items, total=len(items))


@router.post("/food/donations/{donation_id}/requests", response_model=DonationOut, status_code=status.HTTP_201_CREATED)
def request_donation(donation_id: uuid.UUID, body: FoodRequestCreate, user: User = Depends(require_roles(Role.NGO)),
                     db: Session = Depends(get_db), client: Client = Depends(get_client)) -> DonationOut:
    food_service.expire_due(db)
    food_service.request_donation(db, user, donation_id, body.message, client)
    return _detail(db, user, donation_id)


@router.get("/food/requests/mine", response_model=list[RequestOut])
def my_requests(user: User = Depends(require_roles(Role.NGO)), db: Session = Depends(get_db)) -> list[RequestOut]:
    food_service.expire_due(db)
    return [food_service._request_out(db, r, d, include_contact=False) for r, d in food_service.ngo_requests(db, user)]


@router.get("/food/ngo/donations", response_model=DonationList, summary="Donations your NGO has requested")
def ngo_donations(user: User = Depends(require_roles(Role.NGO)), db: Session = Depends(get_db)) -> DonationList:
    food_service.expire_due(db)
    items = []
    for _req, d in food_service.ngo_requests(db, user):
        viewer = food_service.viewer_for(db, user, d)
        items.append(food_service.to_out(db, d, viewer, detail=True))
    return DonationList(items=items, total=len(items))


@router.post("/food/requests/{request_id}/withdraw", response_model=DonationOut)
def withdraw(request_id: uuid.UUID, user: User = Depends(require_roles(Role.NGO)), db: Session = Depends(get_db),
             client: Client = Depends(get_client)) -> DonationOut:
    d = food_service.withdraw_request(db, user, request_id, client)
    return _detail(db, user, d.id)


@router.get("/food/donations/{donation_id}/volunteers", response_model=list[VolunteerCandidate],
            summary="Volunteers near an accepted donation")
def volunteers(donation_id: uuid.UUID, user: User = Depends(require_roles(Role.NGO)), db: Session = Depends(get_db)) -> list[VolunteerCandidate]:
    return food_service.volunteer_candidates(db, user, donation_id)


@router.post("/food/donations/{donation_id}/pickup", response_model=DonationOut, summary="Assign who collects the donation")
def assign(donation_id: uuid.UUID, body: AssignPickup, user: User = Depends(require_roles(Role.NGO)),
           db: Session = Depends(get_db), client: Client = Depends(get_client)) -> DonationOut:
    food_service.expire_due(db)
    food_service.assign_pickup(db, user, donation_id, body, client)
    return _detail(db, user, donation_id)


@router.post("/food/donations/{donation_id}/complete", response_model=DonationOut, summary="Confirm the NGO received it")
def complete(donation_id: uuid.UUID, user: User = Depends(require_roles(Role.NGO)), db: Session = Depends(get_db),
             client: Client = Depends(get_client)) -> DonationOut:
    food_service.complete(db, user, donation_id, client)
    return _detail(db, user, donation_id)


# --- Collector (volunteer or NGO team) ------------------------------------------------------
@router.get("/food/pickups/mine", response_model=DonationList, summary="Pickups assigned to you")
def my_pickups(user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> DonationList:
    food_service.expire_due(db)
    rows = food_service.my_pickups(db, user)
    items = [food_service.to_out(db, d, food_service.viewer_for(db, user, d)) for d in rows]
    return DonationList(items=items, total=len(items))


@router.post("/food/donations/{donation_id}/pickup/decline", response_model=DonationOut)
def decline(donation_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db),
            client: Client = Depends(get_client)) -> DonationOut:
    d = food_service.decline_assignment(db, user, donation_id, client)
    viewer = food_service.viewer_for(db, user, d)
    if viewer.role == "public":  # no longer involved: return a minimal view
        return food_service.to_out(db, d, viewer, detail=False)
    return food_service.to_out(db, d, viewer)


@router.post("/food/donations/{donation_id}/picked-up", response_model=DonationOut)
def picked_up(donation_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db),
              client: Client = Depends(get_client)) -> DonationOut:
    food_service.expire_due(db)
    food_service.mark_picked_up(db, user, donation_id, client)
    return _detail(db, user, donation_id)


@router.post("/food/donations/{donation_id}/delivered", response_model=DonationOut)
def delivered(donation_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db),
              client: Client = Depends(get_client)) -> DonationOut:
    food_service.mark_delivered(db, user, donation_id, client)
    return _detail(db, user, donation_id)


# --- Admin -------------------------------------------------------------------------------------
@router.post("/admin/food/donations/{donation_id}/remove", response_model=DonationOut, tags=["admin"])
def admin_remove(donation_id: uuid.UUID, body: ReasonRequired, admin: User = Depends(require_roles(Role.ADMIN)),
                 db: Session = Depends(get_db), client: Client = Depends(get_client)) -> DonationOut:
    food_service.admin_remove(db, admin, donation_id, body.reason, client)
    return _detail(db, admin, donation_id)
