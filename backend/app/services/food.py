"""Food rescue business rules.

State machine (donation.status) and who may perform each transition:

    DRAFT ──publish (donor)──▶ AVAILABLE ──first request (verified NGO)──▶ REQUESTED
    REQUESTED ──accept a request (donor)──▶ ACCEPTED   (other pending requests → rejected)
    REQUESTED ──last pending request rejected/withdrawn──▶ AVAILABLE
    ACCEPTED ──assign pickup (accepted NGO)──▶ PICKUP_ASSIGNED
    PICKUP_ASSIGNED ──assignee declines──▶ ACCEPTED
    PICKUP_ASSIGNED ──picked up (assignee, NGO or donor)──▶ PICKED_UP
    PICKED_UP ──delivered (assignee or NGO)──▶ DELIVERED
    DELIVERED ──confirm receipt (NGO)──▶ COMPLETED   (impact record written)
    ACCEPTED/PICKUP_ASSIGNED ──NGO withdraws──▶ AVAILABLE (if before the deadline)
    any open state ──donor cancels──▶ CANCELLED
    any non-final state ──admin removes──▶ REJECTED
    AVAILABLE…PICKUP_ASSIGNED past pickup_deadline ──▶ EXPIRED (applied lazily)

Critical transitions lock the donation row (SELECT … FOR UPDATE) so two
requests can never both be accepted.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError
from app.core.security import as_utc, utcnow
from app.models.catalog import OrganizationKind, VerificationStatus
from app.models.enums import Role
from app.models.files import FilePurpose, StoredFile
from app.models.food import (
    EXPIRABLE_STATUSES,
    MEAL_UNITS,
    OPEN_STATUSES,
    TERMINAL_STATUSES,
    DonationStatus,
    FoodCategoryRow,
    FoodDonation,
    FoodPickup,
    FoodRequest,
    ImpactRecord,
    QuantityUnit,
    RequestStatus,
)
from app.models.identity import User
from app.models.organization import Organization, VolunteerProfile
from app.models.system import AuditLog, SystemSetting
from app.schemas.food import (
    AssignPickup,
    DonationFields,
    DonationOut,
    FoodSummary,
    MatchOut,
    Party,
    PickupOut,
    RatingBrief,
    RequestOut,
    TimelineEvent,
    VolunteerCandidate,
)
from app.schemas.onboarding import LocationOut
from app.services import audit, uploads
from app.services.notifications import nearby_ngo_owners, notify, org_owner
from app.services.auth import Client, load_user
from app.services.geo import approximate, bounding_box, haversine_km
from app.services.serializers import LOCATION_FIELDS

ENTITY = "food_donation"
MIN_PUBLISH_LEAD = timedelta(minutes=15)
DEFAULT_WEIGHTS = {"distance": 0.5, "capacity": 0.3, "load": 0.2}
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _err(status: int, code: str, message: str) -> AppError:
    return AppError(status, code, message)


def _not_found() -> AppError:
    return _err(404, "not_found", "Donation not found.")


def _bad_state(action: str) -> AppError:
    return _err(409, "invalid_transition", f"This donation can't be {action} in its current state.")


# --- Expiry -------------------------------------------------------------------------
def expire_due(db: Session) -> None:
    """Mark listings past their pickup deadline as expired (idempotent, cheap)."""
    now = utcnow()
    due = db.scalars(
        select(FoodDonation.id).where(
            FoodDonation.status.in_([s.value for s in EXPIRABLE_STATUSES]),
            FoodDonation.pickup_deadline < now,
        )
    ).all()
    if not due:
        return
    db.execute(
        update(FoodDonation).where(FoodDonation.id.in_(due))
        .values(status=DonationStatus.EXPIRED.value, status_note="Not picked up before the pickup deadline.")
    )
    db.execute(
        update(FoodRequest).where(
            FoodRequest.donation_id.in_(due),
            FoodRequest.status.in_([RequestStatus.PENDING.value, RequestStatus.ACCEPTED.value]),
        ).values(status=RequestStatus.CANCELLED.value, decided_at=now, decision_note="The donation expired.")
    )
    for donation_id, donor_id, title in db.execute(
        select(FoodDonation.id, FoodDonation.donor_user_id, FoodDonation.title).where(FoodDonation.id.in_(due))
    ).all():
        audit.record(db, "food.expired", entity_type=ENTITY, entity_id=donation_id)
        notify(db, [donor_id], "food.expired", f"“{title}” expired", "It wasn't picked up before the pickup deadline.", f"/food/donations/{donation_id}")
    db.commit()


# --- Loading & permissions -----------------------------------------------------------
def _get(db: Session, donation_id: uuid.UUID, lock: bool = False) -> FoodDonation:
    stmt = select(FoodDonation).where(FoodDonation.id == donation_id)
    if lock:
        stmt = stmt.with_for_update()
    donation = db.scalar(stmt.options(selectinload(FoodDonation.requests), selectinload(FoodDonation.pickup)))
    if donation is None:
        raise _not_found()
    return donation


def _status(d: FoodDonation) -> DonationStatus:
    return DonationStatus(d.status)


def verified_ngo(db: Session, user: User) -> Organization:
    org = next((o for o in user.organizations if o.kind == OrganizationKind.NGO.value), None)
    if Role.NGO not in user.role_set or org is None:
        raise _err(403, "forbidden", "Only NGOs can do this.")
    if org.verification_status != VerificationStatus.VERIFIED.value:
        raise _err(403, "ngo_not_verified", "Your NGO must be verified by the EcoLoop team first.")
    return org


def _accepted_request(d: FoodDonation) -> FoodRequest | None:
    return next((r for r in d.requests if r.status == RequestStatus.ACCEPTED.value), None)


def _owns_accepted(db: Session, user: User, d: FoodDonation) -> FoodRequest:
    req = _accepted_request(d)
    org_ids = {o.id for o in user.organizations if o.kind == OrganizationKind.NGO.value}
    if req is None or req.ngo_organization_id not in org_ids:
        raise _not_found()
    return req


def _is_donor(user: User, d: FoodDonation) -> bool:
    return d.donor_user_id == user.id


def _is_assignee(user: User, d: FoodDonation) -> bool:
    return d.pickup is not None and d.pickup.assignee_user_id == user.id


def _category(db: Session, slug: str) -> FoodCategoryRow:
    row = db.get(FoodCategoryRow, slug)
    if row is None or not row.is_active:
        raise _err(422, "invalid_category", "Choose a valid food category.")
    return row


# --- Donor actions --------------------------------------------------------------------
def _apply_fields(db: Session, user: User, d: FoodDonation, body: DonationFields) -> None:
    _category(db, body.category)
    if body.organization_id is not None:
        org = next((o for o in user.organizations if o.id == body.organization_id and o.kind == OrganizationKind.FOOD_BUSINESS.value), None)
        if org is None:
            raise _err(422, "invalid_organization", "Choose one of your own food businesses.")
    if body.photo_file_id is not None:
        uploads.require_ready_file(db, user, body.photo_file_id, FilePurpose.FOOD_PHOTO)
    if body.prepared_at > utcnow() + timedelta(minutes=5):
        raise _err(422, "invalid_time", "The preparation time can't be in the future.")
    d.title = body.title
    d.description = body.description
    d.category_slug = body.category
    d.diet = body.diet.value
    d.quantity = body.quantity
    d.quantity_unit = body.quantity_unit.value
    d.prepared_at = body.prepared_at
    d.storage_method = body.storage_method.value
    d.storage_temperature_c = body.storage_temperature_c
    d.safe_until = body.safe_until
    d.pickup_deadline = body.pickup_deadline
    d.photo_file_id = body.photo_file_id
    d.pickup_notes = body.pickup_notes
    d.organization_id = body.organization_id
    for f in LOCATION_FIELDS:
        setattr(d, f, getattr(body.pickup_location, f))


def _check_publishable(d: FoodDonation) -> None:
    now = utcnow()
    if as_utc(d.pickup_deadline) < now + MIN_PUBLISH_LEAD:
        raise _err(422, "deadline_too_soon", "The pickup deadline must be at least 15 minutes from now.")
    if d.safe_until is not None and as_utc(d.safe_until) <= now:
        raise _err(422, "already_expired", "This food's “safe until” time has passed, so it can't be listed.")


def _announce(db: Session, d: FoodDonation) -> None:
    """Tell verified NGOs whose service area covers the pickup point (in-app)."""
    category = db.get(FoodCategoryRow, d.category_slug)
    notify(db, nearby_ngo_owners(db, d.latitude, d.longitude, d.category_slug, exclude=d.donor_user_id),
           "food.new_listing", f"New donation near you: {d.title}",
           f"{d.quantity:g} {d.quantity_unit} of {category.label.lower() if category else d.category_slug} in {d.city}. "
           f"Pickup by {as_utc(d.pickup_deadline).strftime('%d %b %H:%M UTC')}.", f"/food/donations/{d.id}")


def create(db: Session, user: User, body: DonationFields, publish: bool, client: Client) -> FoodDonation:
    if Role.FOOD_DONOR not in user.role_set:
        raise _err(403, "forbidden", "Only food donors can list donations.")
    d = FoodDonation(donor_user_id=user.id, status=DonationStatus.DRAFT.value)
    _apply_fields(db, user, d, body)
    db.add(d)
    db.flush()
    audit.record(db, "food.created", actor_id=user.id, entity_type=ENTITY, entity_id=d.id, ip=client.ip)
    if publish:
        _check_publishable(d)
        d.status = DonationStatus.AVAILABLE.value
        d.published_at = utcnow()
        audit.record(db, "food.published", actor_id=user.id, entity_type=ENTITY, entity_id=d.id, ip=client.ip)
        _announce(db, d)
    db.commit()
    return d


def update_donation(db: Session, user: User, donation_id: uuid.UUID, body: DonationFields, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    if not _is_donor(user, d):
        raise _not_found()
    if _status(d) not in {DonationStatus.DRAFT, DonationStatus.AVAILABLE}:
        raise _err(409, "invalid_transition", "Listings can't be edited once an NGO has requested them.")
    _apply_fields(db, user, d, body)
    if _status(d) == DonationStatus.AVAILABLE:
        _check_publishable(d)
    audit.record(db, "food.updated", actor_id=user.id, entity_type=ENTITY, entity_id=d.id, ip=client.ip)
    db.commit()
    return d


def publish(db: Session, user: User, donation_id: uuid.UUID, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    if not _is_donor(user, d):
        raise _not_found()
    if _status(d) != DonationStatus.DRAFT:
        raise _bad_state("published")
    _check_publishable(d)
    d.status = DonationStatus.AVAILABLE.value
    d.published_at = utcnow()
    audit.record(db, "food.published", actor_id=user.id, entity_type=ENTITY, entity_id=d.id, ip=client.ip)
    _announce(db, d)
    db.commit()
    return d


def _close_requests(d: FoodDonation, note: str, statuses: Iterable[RequestStatus]) -> None:
    wanted = {s.value for s in statuses}
    for r in d.requests:
        if r.status in wanted:
            r.status = RequestStatus.CANCELLED.value
            r.decided_at = utcnow()
            r.decision_note = note


def cancel(db: Session, user: User, donation_id: uuid.UUID, reason: str | None, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    if not _is_donor(user, d):
        raise _not_found()
    allowed = {DonationStatus.DRAFT, DonationStatus.AVAILABLE, DonationStatus.REQUESTED,
               DonationStatus.ACCEPTED, DonationStatus.PICKUP_ASSIGNED}
    if _status(d) not in allowed:
        raise _bad_state("cancelled")
    d.status = DonationStatus.CANCELLED.value
    d.status_note = reason or "Cancelled by the donor."
    affected = [org_owner(db, r.ngo_organization_id) for r in d.requests if r.status in (RequestStatus.PENDING.value, RequestStatus.ACCEPTED.value)]
    _close_requests(d, "The donor cancelled this donation.", [RequestStatus.PENDING, RequestStatus.ACCEPTED])
    notify(db, [*affected, d.pickup.assignee_user_id if d.pickup else None], "food.cancelled", f"“{d.title}” was cancelled",
           reason or "The donor cancelled this donation.", f"/food/donations/{d.id}")
    audit.record(db, "food.cancelled", actor_id=user.id, entity_type=ENTITY, entity_id=d.id,
                 details={"reason": reason}, ip=client.ip)
    db.commit()
    return d


# --- Requests -----------------------------------------------------------------------------
def request_donation(db: Session, user: User, donation_id: uuid.UUID, message: str | None, client: Client) -> FoodRequest:
    org = verified_ngo(db, user)
    d = _get(db, donation_id, lock=True)
    if _is_donor(user, d):
        raise _err(422, "own_donation", "You can't request your own donation.")
    if _status(d) not in OPEN_STATUSES or as_utc(d.pickup_deadline) <= utcnow():
        raise _err(409, "not_available", "This donation is no longer available.")
    if org.accepted_food_categories and d.category_slug not in org.accepted_food_categories:
        raise _err(422, "category_not_accepted", "Your NGO doesn't accept this food category. Update it in Account if that's changed.")

    existing = next((r for r in d.requests if r.ngo_organization_id == org.id), None)
    if existing is not None:
        if existing.status in (RequestStatus.PENDING.value, RequestStatus.ACCEPTED.value):
            raise _err(409, "already_requested", "Your NGO has already requested this donation.")
        if existing.status == RequestStatus.REJECTED.value:
            raise _err(409, "request_declined", "The donor has already declined your request for this donation.")
        existing.status = RequestStatus.PENDING.value  # reopen a withdrawn request
        existing.message, existing.decided_at, existing.decision_note = message, None, None
        existing.created_at = utcnow()
        req = existing
    else:
        req = FoodRequest(donation_id=d.id, ngo_organization_id=org.id, requested_by_user_id=user.id, message=message)
        db.add(req)
    d.status = DonationStatus.REQUESTED.value
    try:
        db.flush()
    except IntegrityError:  # concurrent duplicate
        db.rollback()
        raise _err(409, "already_requested", "Your NGO has already requested this donation.")
    notify(db, [d.donor_user_id], "food.requested", f"{org.name} requested “{d.title}”",
           message or "Review the request and accept the organization you want to give it to.", f"/food/donations/{d.id}")
    audit.record(db, "food.requested", actor_id=user.id, entity_type=ENTITY, entity_id=d.id,
                 details={"ngo": org.name}, ip=client.ip)
    db.commit()
    return req


def _get_request(db: Session, request_id: uuid.UUID) -> FoodRequest:
    req = db.get(FoodRequest, request_id)
    if req is None:
        raise _err(404, "not_found", "Request not found.")
    return req


def _reopen_if_no_pending(d: FoodDonation) -> None:
    if _status(d) == DonationStatus.REQUESTED and not any(r.status == RequestStatus.PENDING.value for r in d.requests):
        d.status = DonationStatus.AVAILABLE.value


def accept_request(db: Session, user: User, request_id: uuid.UUID, note: str | None, client: Client) -> FoodDonation:
    req = _get_request(db, request_id)
    d = _get(db, req.donation_id, lock=True)  # serialises concurrent accepts
    if not _is_donor(user, d):
        raise _err(404, "not_found", "Request not found.")
    db.refresh(req)
    if _status(d) != DonationStatus.REQUESTED or req.status != RequestStatus.PENDING.value:
        raise _err(409, "invalid_transition", "This request can no longer be accepted.")
    if as_utc(d.pickup_deadline) <= utcnow():
        raise _err(409, "not_available", "The pickup deadline has passed.")
    now = utcnow()
    req.status, req.decided_at, req.decision_note = RequestStatus.ACCEPTED.value, now, note
    for other in d.requests:
        if other.id != req.id and other.status == RequestStatus.PENDING.value:
            other.status, other.decided_at = RequestStatus.REJECTED.value, now
            other.decision_note = "The donor chose another organization."
            notify(db, [org_owner(db, other.ngo_organization_id)], "food.request_declined", f"“{d.title}” went to another organization",
                   None, f"/food/donations/{d.id}")
    notify(db, [org_owner(db, req.ngo_organization_id)], "food.request_accepted", f"Your request for “{d.title}” was accepted",
           "Assign who will collect it before the pickup deadline.", f"/food/donations/{d.id}")
    d.status = DonationStatus.ACCEPTED.value
    audit.record(db, "food.request_accepted", actor_id=user.id, entity_type=ENTITY, entity_id=d.id,
                 details={"request_id": str(req.id)}, ip=client.ip)
    db.commit()
    return d


def reject_request(db: Session, user: User, request_id: uuid.UUID, note: str | None, client: Client) -> FoodDonation:
    req = _get_request(db, request_id)
    d = _get(db, req.donation_id, lock=True)
    if not _is_donor(user, d):
        raise _err(404, "not_found", "Request not found.")
    if req.status != RequestStatus.PENDING.value:
        raise _err(409, "invalid_transition", "Only pending requests can be declined.")
    req.status, req.decided_at, req.decision_note = RequestStatus.REJECTED.value, utcnow(), note
    _reopen_if_no_pending(d)
    notify(db, [org_owner(db, req.ngo_organization_id)], "food.request_declined", f"Your request for “{d.title}” was declined",
           note, f"/food/donations/{d.id}")
    audit.record(db, "food.request_rejected", actor_id=user.id, entity_type=ENTITY, entity_id=d.id,
                 details={"request_id": str(req.id)}, ip=client.ip)
    db.commit()
    return d


def withdraw_request(db: Session, user: User, request_id: uuid.UUID, client: Client) -> FoodDonation:
    req = _get_request(db, request_id)
    org_ids = {o.id for o in user.organizations if o.kind == OrganizationKind.NGO.value}
    if req.ngo_organization_id not in org_ids:
        raise _err(404, "not_found", "Request not found.")
    d = _get(db, req.donation_id, lock=True)
    db.refresh(req)
    if req.status == RequestStatus.PENDING.value:
        req.status, req.decided_at = RequestStatus.WITHDRAWN.value, utcnow()
        _reopen_if_no_pending(d)
    elif req.status == RequestStatus.ACCEPTED.value and _status(d) in {DonationStatus.ACCEPTED, DonationStatus.PICKUP_ASSIGNED}:
        req.status, req.decided_at = RequestStatus.WITHDRAWN.value, utcnow()
        if d.pickup is not None:
            db.delete(d.pickup)
        d.status = DonationStatus.AVAILABLE.value if as_utc(d.pickup_deadline) > utcnow() else DonationStatus.EXPIRED.value
    else:
        raise _err(409, "invalid_transition", "This request can no longer be withdrawn.")
    notify(db, [d.donor_user_id], "food.request_withdrawn", f"An organization withdrew its request for “{d.title}”",
           "Your listing is open to other NGOs again." if d.status == DonationStatus.AVAILABLE.value else None, f"/food/donations/{d.id}")
    audit.record(db, "food.request_withdrawn", actor_id=user.id, entity_type=ENTITY, entity_id=d.id,
                 details={"request_id": str(req.id)}, ip=client.ip)
    db.commit()
    return d


# --- Pickup -------------------------------------------------------------------------------
def volunteer_candidates(db: Session, user: User, donation_id: uuid.UUID) -> list[VolunteerCandidate]:
    d = _get(db, donation_id)
    _owns_accepted(db, user, d)
    lat0, lat1, lon0, lon1 = bounding_box(d.latitude, d.longitude, 100)
    rows = db.execute(
        select(User, VolunteerProfile)
        .join(VolunteerProfile, VolunteerProfile.user_id == User.id)
        .where(User.is_active.is_(True))
        .options(selectinload(User.profile), selectinload(User.roles))
    ).all()
    today = WEEKDAYS[utcnow().weekday()]
    out = []
    for u, v in rows:
        p = u.profile
        if u.id == user.id or p is None or p.latitude is None or p.longitude is None or Role.VOLUNTEER not in u.role_set:
            continue
        if not (lat0 <= p.latitude <= lat1 and lon0 <= p.longitude <= lon1):
            continue
        dist = haversine_km(d.latitude, d.longitude, p.latitude, p.longitude)
        if dist > v.service_radius_km:
            continue
        out.append(VolunteerCandidate(user_id=u.id, name=p.full_name or "Volunteer", distance_km=round(dist, 1),
                                      vehicle_type=v.vehicle_type, available_today=today in v.availability_days))
    out.sort(key=lambda c: (not c.available_today, c.distance_km))
    return out[:25]


def assign_pickup(db: Session, user: User, donation_id: uuid.UUID, body: AssignPickup, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    req = _owns_accepted(db, user, d)
    if _status(d) not in {DonationStatus.ACCEPTED, DonationStatus.PICKUP_ASSIGNED}:
        raise _bad_state("assigned")
    assignee_id = user.id
    if body.assignee_user_id is not None and body.assignee_user_id != user.id:
        allowed = {c.user_id for c in volunteer_candidates(db, user, donation_id)}
        if body.assignee_user_id not in allowed:
            raise _err(422, "invalid_assignee", "Choose a volunteer from the suggested list.")
        assignee_id = body.assignee_user_id
    pickup = d.pickup or FoodPickup(donation_id=d.id, request_id=req.id)
    pickup.assignee_user_id = assignee_id
    pickup.assigned_by_user_id = user.id
    pickup.assigned_at = utcnow()
    pickup.notes = body.notes
    if d.pickup is None:
        db.add(pickup)
    d.status = DonationStatus.PICKUP_ASSIGNED.value
    if assignee_id != user.id:
        notify(db, [assignee_id], "food.pickup_assigned", f"You've been asked to collect “{d.title}”",
               f"Pickup by {as_utc(d.pickup_deadline).strftime('%d %b %H:%M UTC')}. Open it for the address and contacts.",
               f"/food/donations/{d.id}")
    notify(db, [d.donor_user_id], "food.pickup_assigned", f"A collector is assigned for “{d.title}”", None, f"/food/donations/{d.id}")
    audit.record(db, "food.pickup_assigned", actor_id=user.id, entity_type=ENTITY, entity_id=d.id,
                 details={"to": "ngo_team" if assignee_id == user.id else "volunteer"}, ip=client.ip)
    db.commit()
    return d


def decline_assignment(db: Session, user: User, donation_id: uuid.UUID, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    if not _is_assignee(user, d):
        raise _not_found()
    if _status(d) != DonationStatus.PICKUP_ASSIGNED:
        raise _bad_state("handed back")
    d.pickup.assignee_user_id = None  # type: ignore[union-attr]
    d.pickup.assigned_at = None  # type: ignore[union-attr]
    d.status = DonationStatus.ACCEPTED.value
    notify(db, [_ngo_owner(db, d)], "food.pickup_declined", f"The collector handed back “{d.title}”",
           "Assign your team or another volunteer.", f"/food/donations/{d.id}")
    audit.record(db, "food.pickup_declined", actor_id=user.id, entity_type=ENTITY, entity_id=d.id, ip=client.ip)
    db.commit()
    return d


def _ngo_owner(db: Session, d: FoodDonation) -> uuid.UUID | None:
    req = _accepted_request(d)
    if req is None:
        return None
    org = db.get(Organization, req.ngo_organization_id)
    return org.owner_user_id if org else None


def mark_picked_up(db: Session, user: User, donation_id: uuid.UUID, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    if not (_is_assignee(user, d) or _ngo_owner(db, d) == user.id or _is_donor(user, d)):
        raise _not_found()
    if _status(d) != DonationStatus.PICKUP_ASSIGNED:
        raise _bad_state("marked as picked up")
    d.pickup.picked_up_at = utcnow()  # type: ignore[union-attr]
    d.status = DonationStatus.PICKED_UP.value
    notify(db, [i for i in (d.donor_user_id, _ngo_owner(db, d)) if i != user.id], "food.picked_up", f"“{d.title}” was picked up",
           None, f"/food/donations/{d.id}")
    audit.record(db, "food.picked_up", actor_id=user.id, entity_type=ENTITY, entity_id=d.id, ip=client.ip)
    db.commit()
    return d


def mark_delivered(db: Session, user: User, donation_id: uuid.UUID, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    if not (_is_assignee(user, d) or _ngo_owner(db, d) == user.id):
        raise _not_found()
    if _status(d) != DonationStatus.PICKED_UP:
        raise _bad_state("marked as delivered")
    d.pickup.delivered_at = utcnow()  # type: ignore[union-attr]
    d.status = DonationStatus.DELIVERED.value
    notify(db, [i for i in (d.donor_user_id, _ngo_owner(db, d)) if i != user.id], "food.delivered", f"“{d.title}” was delivered",
           "The NGO will confirm when it's received." , f"/food/donations/{d.id}")
    audit.record(db, "food.delivered", actor_id=user.id, entity_type=ENTITY, entity_id=d.id, ip=client.ip)
    db.commit()
    return d


def complete(db: Session, user: User, donation_id: uuid.UUID, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    req = _owns_accepted(db, user, d)
    if _status(d) != DonationStatus.DELIVERED:
        raise _bad_state("completed")
    now = utcnow()
    d.status, d.completed_at = DonationStatus.COMPLETED.value, now
    unit = QuantityUnit(d.quantity_unit)
    db.add(ImpactRecord(
        module="food", source_id=d.id, donor_user_id=d.donor_user_id, organization_id=req.ngo_organization_id,
        category_slug=d.category_slug, quantity=d.quantity, unit=unit.value,
        estimated_meals=d.quantity if unit in MEAL_UNITS else None,
        weight_kg=d.quantity if unit == QuantityUnit.KG else None, completed_at=now,
    ))
    notify(db, [d.donor_user_id], "food.completed", f"“{d.title}” reached the people who need it",
           "Thank you for donating through EcoLoop.", f"/food/donations/{d.id}")
    ngo = db.get(Organization, req.ngo_organization_id)
    if ngo is not None:
        # Both sides are asked to rate the other (reviews open for 60 days).
        notify(db, [d.donor_user_id], "review.request", f"Rate {ngo.name} for “{d.title}”",
               "Your rating helps other donors choose who to work with.", f"/food/donations/{d.id}#reviews")
        notify(db, [ngo.owner_user_id], "review.request", f"Rate the donor of “{d.title}”",
               "Your rating helps other NGOs know what to expect.", f"/food/donations/{d.id}#reviews")
    audit.record(db, "food.completed", actor_id=user.id, entity_type=ENTITY, entity_id=d.id, ip=client.ip)
    db.commit()
    return d


def admin_remove(db: Session, admin: User, donation_id: uuid.UUID, reason: str, client: Client) -> FoodDonation:
    d = _get(db, donation_id, lock=True)
    if _status(d) in TERMINAL_STATUSES:
        raise _bad_state("removed")
    d.status, d.status_note = DonationStatus.REJECTED.value, reason
    _close_requests(d, "The listing was removed by EcoLoop.", [RequestStatus.PENDING, RequestStatus.ACCEPTED])
    notify(db, [d.donor_user_id], "food.removed", f"“{d.title}” was removed by EcoLoop", reason, f"/food/donations/{d.id}")
    audit.record(db, "food.removed_by_admin", actor_id=admin.id, entity_type=ENTITY, entity_id=d.id,
                 details={"reason": reason}, ip=client.ip)
    db.commit()
    return d


# --- Reading -----------------------------------------------------------------------------
@dataclass
class Viewer:
    user: User
    role: str  # donor | ngo | collector | admin | public
    ngo: Organization | None


def viewer_for(db: Session, user: User, d: FoodDonation) -> Viewer:
    ngo = next((o for o in user.organizations if o.kind == OrganizationKind.NGO.value), None)
    if _is_donor(user, d):
        return Viewer(user, "donor", ngo)
    accepted = _accepted_request(d)
    if ngo is not None and accepted is not None and accepted.ngo_organization_id == ngo.id:
        return Viewer(user, "ngo", ngo)
    if _is_assignee(user, d):
        return Viewer(user, "collector", ngo)
    if Role.ADMIN in user.role_set:
        return Viewer(user, "admin", ngo)
    if ngo is not None and any(r.ngo_organization_id == ngo.id for r in d.requests):
        return Viewer(user, "ngo", ngo)  # requested, not (yet) accepted: limited view below
    return Viewer(user, "public", ngo)


def get_visible(db: Session, user: User, donation_id: uuid.UUID) -> tuple[FoodDonation, Viewer]:
    d = _get(db, donation_id)
    v = viewer_for(db, user, d)
    if v.role == "public" and _status(d) not in OPEN_STATUSES:
        raise _not_found()  # drafts and closed listings are private
    return d, v


def _party_for_user(db: Session, user_id: uuid.UUID | None) -> Party | None:
    u = load_user(db, user_id) if user_id else None
    if u is None:
        return None
    return Party(name=u.profile.full_name if u.profile else "", phone=u.profile.phone if u.profile else None, email=u.email)


def _org_party(org: Organization | None, db: Session) -> Party | None:
    if org is None:
        return None
    owner = _party_for_user(db, org.owner_user_id)
    return Party(name=org.name, phone=org.contact_phone or (owner.phone if owner else None),
                 email=org.contact_email or (owner.email if owner else None))


def _request_out(db: Session, r: FoodRequest, d: FoodDonation, include_contact: bool) -> RequestOut:
    org = db.get(Organization, r.ngo_organization_id)
    return RequestOut(
        id=r.id, donation_id=r.donation_id, status=RequestStatus(r.status), message=r.message,
        decision_note=r.decision_note, created_at=r.created_at, decided_at=r.decided_at,
        ngo_id=r.ngo_organization_id, ngo_name=org.name if org else "NGO", ngo_city=org.city if org else "",
        ngo_distance_km=round(haversine_km(d.latitude, d.longitude, org.latitude, org.longitude), 1) if org else None,
        ngo_contact=_org_party(org, db) if include_contact and r.status == RequestStatus.ACCEPTED.value else None,
        ngo_rating=_rating_org(db, r.ngo_organization_id),
    )


def _rating_org(db: Session, org_id: uuid.UUID) -> RatingBrief:
    from app.services import reviews

    b = reviews.brief_for_org(db, org_id)
    return RatingBrief(average=b.average, count=b.count)


def _rating_user(db: Session, user_id: uuid.UUID) -> RatingBrief:
    from app.services import reviews

    b = reviews.brief_for_user(db, user_id, context="food")
    return RatingBrief(average=b.average, count=b.count)


def _timeline(db: Session, d: FoodDonation) -> list[TimelineEvent]:
    rows = db.scalars(
        select(AuditLog).where(AuditLog.entity_type == ENTITY, AuditLog.entity_id == str(d.id)).order_by(AuditLog.created_at)
    ).all()
    from app.services.history import actor_names

    biz = db.get(Organization, d.organization_id) if d.organization_id else None
    ngos = [db.get(Organization, rq.ngo_organization_id) for rq in d.requests]
    names = actor_names(db, {r.actor_user_id for r in rows}, [biz, *ngos])
    out = []
    for row in rows:
        note = (row.details or {}).get("reason") if row.details else None
        out.append(TimelineEvent(action=row.action.removeprefix("food."), at=row.created_at, note=note,
                                 by=names.get(row.actor_user_id) if row.actor_user_id else None))
    return out


def to_out(db: Session, d: FoodDonation, v: Viewer, distance_from: tuple[float, float] | None = None,
           photo_url: bool = True, detail: bool = True) -> DonationOut:
    donor = load_user(db, d.donor_user_id)
    biz = db.get(Organization, d.organization_id) if d.organization_id else None
    category = db.get(FoodCategoryRow, d.category_slug)
    accepted = _accepted_request(d)
    full_access = v.role in {"donor", "collector", "admin"} or (
        v.role == "ngo" and accepted is not None and v.ngo is not None and accepted.ngo_organization_id == v.ngo.id
    )
    photo = db.get(StoredFile, d.photo_file_id) if d.photo_file_id and photo_url else None
    out = DonationOut(
        id=d.id, status=_status(d), status_note=d.status_note, title=d.title, description=d.description,
        category=d.category_slug, category_label=category.label if category else d.category_slug,
        diet=d.diet, quantity=d.quantity, quantity_unit=d.quantity_unit, prepared_at=d.prepared_at,  # type: ignore[arg-type]
        storage_method=d.storage_method, storage_temperature_c=d.storage_temperature_c,  # type: ignore[arg-type]
        safe_until=d.safe_until, pickup_deadline=d.pickup_deadline, pickup_notes=d.pickup_notes if full_access else None,
        photo_url=uploads.view_url(photo), photo_file_id=d.photo_file_id if v.role == "donor" else None,
        donor_name=(donor.profile.full_name if donor and donor.profile else "Donor"),
        donor_organization=biz.name if biz else None,
        donor_id=d.donor_user_id, donor_rating=_rating_user(db, d.donor_user_id),
        location=LocationOut(**{f: getattr(d, f) for f in LOCATION_FIELDS}) if full_access else None,
        approx_latitude=approximate(d.latitude), approx_longitude=approximate(d.longitude), city=d.city,
        distance_km=round(haversine_km(distance_from[0], distance_from[1], d.latitude, d.longitude), 1) if distance_from else None,
        published_at=d.published_at, created_at=d.created_at, completed_at=d.completed_at, viewer_role=v.role,
    )
    if not detail:
        return out
    if full_access and v.role != "donor":
        out.donor_contact = _party_for_user(db, d.donor_user_id)
        if biz is not None:
            out.donor_contact.name = f"{biz.name} ({out.donor_contact.name})" if out.donor_contact else biz.name
    if accepted is not None and full_access:
        out.accepted_ngo = _org_party(db.get(Organization, accepted.ngo_organization_id), db)
    if v.role in {"donor", "admin"}:
        out.requests = [_request_out(db, r, d, include_contact=True) for r in d.requests]
    if v.ngo is not None:
        mine = next((r for r in d.requests if r.ngo_organization_id == v.ngo.id), None)
        out.my_request = _request_out(db, mine, d, include_contact=False) if mine else None
        out.can_request = (
            v.ngo.verification_status == VerificationStatus.VERIFIED.value and v.role != "donor"
            and _status(d) in OPEN_STATUSES and (mine is None or mine.status == RequestStatus.WITHDRAWN.value)
        )
    if d.pickup is not None and full_access:
        assignee = _party_for_user(db, d.pickup.assignee_user_id)
        out.pickup = PickupOut(
            assignee_name=assignee.name if assignee else None, assignee_phone=assignee.phone if assignee else None,
            assignee_is_ngo_team=d.pickup.assignee_user_id is not None and d.pickup.assignee_user_id == _ngo_owner(db, d),
            assigned_at=d.pickup.assigned_at, picked_up_at=d.pickup.picked_up_at, delivered_at=d.pickup.delivered_at,
            notes=d.pickup.notes,
        )
    if v.role in {"donor", "admin"} or full_access:
        out.timeline = _timeline(db, d)
    return out


def my_donations(db: Session, user: User, statuses: list[DonationStatus] | None) -> list[FoodDonation]:
    stmt = select(FoodDonation).where(FoodDonation.donor_user_id == user.id).options(
        selectinload(FoodDonation.requests), selectinload(FoodDonation.pickup)
    ).order_by(FoodDonation.created_at.desc())
    if statuses:
        stmt = stmt.where(FoodDonation.status.in_([s.value for s in statuses]))
    return list(db.scalars(stmt.limit(200)).all())


def discover(db: Session, user: User, lat: float | None, lon: float | None, radius_km: float | None,
             category: str | None, diet: str | None, min_quantity: float | None, deadline_within_hours: float | None,
             sort: str) -> tuple[list[FoodDonation], tuple[float, float], Organization]:
    org = verified_ngo(db, user)
    origin = (lat, lon) if lat is not None and lon is not None else (org.latitude, org.longitude)
    radius = radius_km or org.service_radius_km or 25
    lat0, lat1, lon0, lon1 = bounding_box(origin[0], origin[1], radius)
    stmt = select(FoodDonation).where(
        FoodDonation.status.in_([s.value for s in OPEN_STATUSES]),
        FoodDonation.pickup_deadline > utcnow(),
        FoodDonation.donor_user_id != user.id,
        FoodDonation.latitude.between(lat0, lat1),
        FoodDonation.longitude.between(lon0, lon1),
    ).options(selectinload(FoodDonation.requests), selectinload(FoodDonation.pickup))
    if category:
        stmt = stmt.where(FoodDonation.category_slug == category)
    if diet:
        stmt = stmt.where(FoodDonation.diet == diet)
    if min_quantity:
        stmt = stmt.where(FoodDonation.quantity >= min_quantity)
    if deadline_within_hours:
        stmt = stmt.where(FoodDonation.pickup_deadline <= utcnow() + timedelta(hours=deadline_within_hours))
    rows = [d for d in db.scalars(stmt.limit(500)).all()
            if haversine_km(origin[0], origin[1], d.latitude, d.longitude) <= radius]
    if sort == "deadline":
        rows.sort(key=lambda d: as_utc(d.pickup_deadline))
    elif sort == "newest":
        rows.sort(key=lambda d: as_utc(d.published_at or d.created_at), reverse=True)
    else:
        rows.sort(key=lambda d: haversine_km(origin[0], origin[1], d.latitude, d.longitude))
    return rows[:100], origin, org


def ngo_requests(db: Session, user: User) -> list[tuple[FoodRequest, FoodDonation]]:
    org_ids = [o.id for o in user.organizations if o.kind == OrganizationKind.NGO.value]
    if not org_ids:
        raise _err(403, "forbidden", "Only NGOs have requests.")
    rows = db.execute(
        select(FoodRequest, FoodDonation).join(FoodDonation, FoodDonation.id == FoodRequest.donation_id)
        .where(FoodRequest.ngo_organization_id.in_(org_ids))
        .options(selectinload(FoodDonation.requests), selectinload(FoodDonation.pickup))
        .order_by(FoodRequest.created_at.desc()).limit(200)
    ).all()
    return [(r, d) for r, d in rows]


def my_pickups(db: Session, user: User) -> list[FoodDonation]:
    return list(db.scalars(
        select(FoodDonation).join(FoodPickup, FoodPickup.donation_id == FoodDonation.id)
        .where(FoodPickup.assignee_user_id == user.id)
        .options(selectinload(FoodDonation.requests), selectinload(FoodDonation.pickup))
        .order_by(FoodDonation.pickup_deadline.desc()).limit(200)
    ).all())


# --- Matching -------------------------------------------------------------------------------
def _weights(db: Session) -> dict[str, float]:
    row = db.get(SystemSetting, "food_matching_weights")
    weights = dict(DEFAULT_WEIGHTS)
    if row and isinstance(row.value, dict):
        weights.update({k: float(v) for k, v in row.value.items() if k in DEFAULT_WEIGHTS})
    total = sum(weights.values()) or 1.0
    return {k: v / total for k, v in weights.items()}


def matches(db: Session, user: User, donation_id: uuid.UUID) -> list[MatchOut]:
    """Rank verified NGOs for a donation. Deterministic; no AI involved.

    Eligibility: verified, accepts the category, donation within the NGO's
    service radius. Score = weighted sum of
      distance  1 - d / radius             (closer is better)
      capacity  min(1, capacity / qty) for serving units, else 0.5 (unknown fit)
      load      1 / (1 + active accepted donations)   (spreads donations out)
    """
    d = _get(db, donation_id)
    if not _is_donor(user, d) and Role.ADMIN not in user.role_set:
        raise _not_found()
    w = _weights(db)
    active = dict(db.execute(
        select(FoodRequest.ngo_organization_id, func.count())
        .join(FoodDonation, FoodDonation.id == FoodRequest.donation_id)
        .where(FoodRequest.status == RequestStatus.ACCEPTED.value,
               FoodDonation.status.in_([DonationStatus.ACCEPTED.value, DonationStatus.PICKUP_ASSIGNED.value, DonationStatus.PICKED_UP.value]))
        .group_by(FoodRequest.ngo_organization_id)
    ).all())
    requested = {r.ngo_organization_id for r in d.requests}
    orgs = db.scalars(select(Organization).where(
        Organization.kind == OrganizationKind.NGO.value,
        Organization.verification_status == VerificationStatus.VERIFIED.value,
        Organization.owner_user_id != user.id,
    )).all()
    out = []
    for org in orgs:
        radius = org.service_radius_km or 10
        dist = haversine_km(d.latitude, d.longitude, org.latitude, org.longitude)
        if dist > radius or (org.accepted_food_categories and d.category_slug not in org.accepted_food_categories):
            continue
        reasons = [f"{dist:.1f} km away (within its {radius:g} km service area)"]
        category = db.get(FoodCategoryRow, d.category_slug)
        reasons.append(f"Accepts {category.label.lower() if category else d.category_slug}")
        if QuantityUnit(d.quantity_unit) in MEAL_UNITS and org.daily_meal_capacity:
            capacity = min(1.0, org.daily_meal_capacity / d.quantity)
            reasons.append(f"Can distribute {org.daily_meal_capacity} meals/day")
        else:
            capacity = 0.5
        load_count = int(active.get(org.id, 0))
        load = 1 / (1 + load_count)
        reasons.append("No pickups in progress" if load_count == 0 else f"{load_count} pickup(s) in progress")
        score = w["distance"] * (1 - dist / radius) + w["capacity"] * capacity + w["load"] * load
        out.append(MatchOut(organization_id=org.id, name=org.name, city=org.city, distance_km=round(dist, 1),
                            score=round(score, 3), reasons=reasons, has_requested=org.id in requested))
    out.sort(key=lambda m: (-m.score, m.distance_km))
    return out[:10]


# --- Analytics ------------------------------------------------------------------------------
MEALS_NOTE = "Estimate: counts 1 meal per plate or portion. Food listed in kg, litres, packets etc. isn't converted."
RATE_NOTE = "Completed ÷ (completed + expired + cancelled after publishing)."


def summary(db: Session, donor_id: uuid.UUID | None = None) -> FoodSummary:
    impact = select(ImpactRecord).where(ImpactRecord.module == "food")
    if donor_id:
        impact = impact.where(ImpactRecord.donor_user_id == donor_id)
    records = db.scalars(impact).all()
    by_unit: dict[str, float] = {}
    for r in records:
        by_unit[r.unit] = by_unit.get(r.unit, 0) + r.quantity
    meals = sum(r.estimated_meals or 0 for r in records)

    base = select(func.count()).select_from(FoodDonation)
    if donor_id:
        base = base.where(FoodDonation.donor_user_id == donor_id)
    def count(*conds: Any) -> int:
        return int(db.scalar(base.where(*conds)) or 0)
    completed = count(FoodDonation.status == DonationStatus.COMPLETED.value)
    failed = count(FoodDonation.status.in_([DonationStatus.EXPIRED.value, DonationStatus.CANCELLED.value]),
                   FoodDonation.published_at.is_not(None))
    open_now = count(FoodDonation.status.in_([s.value for s in OPEN_STATUSES]))
    since = utcnow() - timedelta(days=30)
    donors = db.scalar(select(func.count(func.distinct(FoodDonation.donor_user_id))).where(FoodDonation.published_at >= since)) or 0
    ngos = db.scalar(select(func.count(func.distinct(FoodRequest.ngo_organization_id))).where(
        FoodRequest.status == RequestStatus.ACCEPTED.value)) or 0
    return FoodSummary(
        completed_donations=completed, quantity_by_unit={k: round(v, 2) for k, v in by_unit.items()},
        estimated_meals=round(meals, 1), estimated_meals_note=MEALS_NOTE,
        active_donors_30d=int(donors), participating_ngos=int(ngos),
        completion_rate=round(completed / (completed + failed), 3) if completed + failed else None,
        completion_rate_note=RATE_NOTE, open_donations=open_now,
    )
