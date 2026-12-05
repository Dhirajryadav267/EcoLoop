from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_onboarded_user, require_roles
from app.db.session import get_db
from app.models.enums import Role
from app.models.ewaste import EwasteCategoryRow
from app.models.identity import User
from app.schemas.ewaste import (
    ChooseRecycler,
    ClassificationOut,
    ClassifyRequest,
    EwasteRequestCreate,
    EwasteRequestList,
    EwasteRequestOut,
    EwasteSummary,
    Reason,
    RecordReceipt,
    RecyclerMatch,
    SchedulePickup,
)
from app.services import ewaste as svc
from app.services.auth import Client

router = APIRouter(tags=["ewaste"])


class EwasteCategoryOut(BaseModel):
    slug: str
    label: str
    description: str | None


def _detail(db: Session, user: User, request_id: uuid.UUID) -> EwasteRequestOut:
    r, role = svc.get_visible(db, user, request_id)
    return svc.to_out(db, r, role)


@router.get("/ewaste/categories", response_model=list[EwasteCategoryOut])
def categories(db: Session = Depends(get_db)) -> list[EwasteCategoryOut]:
    rows = db.scalars(select(EwasteCategoryRow).where(EwasteCategoryRow.is_active.is_(True)).order_by(EwasteCategoryRow.sort_order))
    return [EwasteCategoryOut(slug=r.slug, label=r.label, description=r.description) for r in rows]


@router.get("/analytics/ewaste/summary", response_model=EwasteSummary, tags=["analytics"])
def ewaste_summary(db: Session = Depends(get_db)) -> EwasteSummary:
    return svc.summary(db)


@router.get("/ewaste/impact/mine", response_model=EwasteSummary)
def my_impact(user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> EwasteSummary:
    return svc.summary(db, citizen_id=user.id)


# --- Citizen ------------------------------------------------------------------------------
@router.post("/ewaste/classify", response_model=ClassificationOut,
             summary="Suggest a category for an uploaded photo (the user must confirm it)")
def classify(body: ClassifyRequest, user: User = Depends(require_roles(Role.CITIZEN)), db: Session = Depends(get_db),
             client: Client = Depends(get_client)) -> ClassificationOut:
    return svc.classify_photo(db, user, body.file_id, client)


@router.post("/ewaste/requests", response_model=EwasteRequestOut, status_code=status.HTTP_201_CREATED)
def create(body: EwasteRequestCreate, user: User = Depends(require_roles(Role.CITIZEN)), db: Session = Depends(get_db),
           client: Client = Depends(get_client)) -> EwasteRequestOut:
    r = svc.create_request(db, user, body, client)
    return _detail(db, user, r.id)


@router.get("/ewaste/requests/mine", response_model=EwasteRequestList)
def mine(user: User = Depends(require_roles(Role.CITIZEN)), db: Session = Depends(get_db)) -> EwasteRequestList:
    items = [svc.to_out(db, r, "citizen", with_timeline=False) for r in svc.my_requests(db, user)]
    return EwasteRequestList(items=items, total=len(items))


@router.get("/ewaste/requests/{request_id}", response_model=EwasteRequestOut)
def detail(request_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> EwasteRequestOut:
    return _detail(db, user, request_id)


@router.get("/ewaste/requests/{request_id}/matches", response_model=list[RecyclerMatch],
            summary="Recyclers ranked for this request, with reasons")
def matches(request_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> list[RecyclerMatch]:
    return svc.recycler_matches(db, user, request_id)


@router.post("/ewaste/requests/{request_id}/recycler", response_model=EwasteRequestOut)
def choose(request_id: uuid.UUID, body: ChooseRecycler, user: User = Depends(require_roles(Role.CITIZEN)),
           db: Session = Depends(get_db), client: Client = Depends(get_client)) -> EwasteRequestOut:
    svc.choose_recycler(db, user, request_id, body.organization_id, client)
    return _detail(db, user, request_id)


@router.post("/ewaste/requests/{request_id}/cancel", response_model=EwasteRequestOut)
def cancel(request_id: uuid.UUID, body: Reason, user: User = Depends(require_roles(Role.CITIZEN)),
           db: Session = Depends(get_db), client: Client = Depends(get_client)) -> EwasteRequestOut:
    svc.cancel(db, user, request_id, body.reason, client)
    return _detail(db, user, request_id)


# --- Recycler -----------------------------------------------------------------------------
@router.get("/ewaste/recycler/requests", response_model=EwasteRequestList, summary="Requests assigned to your recycling organization")
def recycler_requests(user: User = Depends(require_roles(Role.RECYCLER)), db: Session = Depends(get_db)) -> EwasteRequestList:
    rows, org = svc.recycler_requests(db, user)
    items = [svc.to_out(db, r, "recycler", distance_from=(org.latitude, org.longitude), with_timeline=False) for r in rows]
    return EwasteRequestList(items=items, total=len(items))


@router.post("/ewaste/requests/{request_id}/accept", response_model=EwasteRequestOut)
def accept(request_id: uuid.UUID, user: User = Depends(require_roles(Role.RECYCLER)), db: Session = Depends(get_db),
           client: Client = Depends(get_client)) -> EwasteRequestOut:
    svc.recycler_accept(db, user, request_id, client)
    return _detail(db, user, request_id)


@router.post("/ewaste/requests/{request_id}/reject", response_model=EwasteRequestOut,
             summary="Decline (the request returns to the citizen to choose another recycler)")
def reject(request_id: uuid.UUID, body: Reason, user: User = Depends(require_roles(Role.RECYCLER)),
           db: Session = Depends(get_db), client: Client = Depends(get_client)) -> EwasteRequestOut:
    r = svc.recycler_reject(db, user, request_id, body.reason, client)
    return svc.to_out(db, r, "recycler", with_timeline=False)


@router.post("/ewaste/requests/{request_id}/schedule", response_model=EwasteRequestOut)
def schedule(request_id: uuid.UUID, body: SchedulePickup, user: User = Depends(require_roles(Role.RECYCLER)),
             db: Session = Depends(get_db), client: Client = Depends(get_client)) -> EwasteRequestOut:
    svc.schedule_pickup(db, user, request_id, body, client)
    return _detail(db, user, request_id)


@router.post("/ewaste/requests/{request_id}/received", response_model=EwasteRequestOut, summary="Record receipt and weight")
def received(request_id: uuid.UUID, body: RecordReceipt, user: User = Depends(require_roles(Role.RECYCLER)),
             db: Session = Depends(get_db), client: Client = Depends(get_client)) -> EwasteRequestOut:
    svc.record_receipt(db, user, request_id, body, client)
    return _detail(db, user, request_id)


@router.post("/ewaste/requests/{request_id}/{step}", response_model=EwasteRequestOut,
             summary="Advance: picked-up | processing | recycled | complete")
def step(request_id: uuid.UUID, step: str, user: User = Depends(require_roles(Role.RECYCLER)),
         db: Session = Depends(get_db), client: Client = Depends(get_client)) -> EwasteRequestOut:
    svc.recycler_step(db, user, request_id, step, client)
    return _detail(db, user, request_id)
