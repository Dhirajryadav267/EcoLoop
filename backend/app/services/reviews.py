"""Ratings and reviews after completed work.

Rules
- Only for completed donations / collections, within REVIEW_WINDOW_DAYS.
- Food: the donor reviews the NGO whose request was accepted; that NGO (its
  owner) reviews the donor. E-waste: the citizen reviews the recycler; the
  recycler (its owner) reviews the citizen.
- One review per side; no edits, so ratings can't be changed in retaliation.
- Averages count visible reviews only; admins can hide abusive ones.
- Other people see the reviewer's first name (or the NGO's name), never
  contact details.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import utcnow
from app.models.ewaste import EwasteRequest, EwasteStatus
from app.models.food import DonationStatus, FoodDonation
from app.models.identity import Profile, User
from app.models.organization import Organization
from app.models.review import Review
from app.services import audit
from app.services import food as food_service
from app.services.notifications import notify

REVIEW_WINDOW_DAYS = 60
MAX_COMMENT = 1000


@dataclass
class Brief:
    average: float | None
    count: int


def _first_name(db: Session, user_id: uuid.UUID | None) -> str:
    if user_id is None:
        return "Former member"
    name = db.scalar(select(Profile.full_name).where(Profile.user_id == user_id)) or ""
    return name.split()[0] if name.split() else "A member"


def _ensure_aware(dt):  # type: ignore[no-untyped-def]
    from datetime import UTC

    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=UTC)


# --- Who may review what ------------------------------------------------------------------------
@dataclass
class Eligibility:
    role: str | None  # donor | ngo | None
    subject_user_id: uuid.UUID | None = None
    subject_org: Organization | None = None
    reason: str | None = None  # why reviewing isn't possible (when role is None or window closed)
    closes_at: object | None = None


def eligibility(db: Session, user: User, d: FoodDonation) -> Eligibility:
    accepted = food_service._accepted_request(d)  # noqa: SLF001 - shared domain helper
    ngo_org = db.get(Organization, accepted.ngo_organization_id) if accepted else None
    if d.donor_user_id == user.id:
        role, subject_user, subject_org = "donor", None, ngo_org
    elif ngo_org is not None and ngo_org.owner_user_id == user.id:
        role, subject_user, subject_org = "ngo", d.donor_user_id, None
    else:
        return Eligibility(role=None, reason="Only the donor and the NGO that collected the food can review.")
    if d.status != DonationStatus.COMPLETED.value or ngo_org is None:
        return Eligibility(role=role, subject_user_id=subject_user, subject_org=subject_org,
                           reason="Reviews open once the donation is completed.")
    closes = _ensure_aware(d.completed_at or d.updated_at) + timedelta(days=REVIEW_WINDOW_DAYS)
    if utcnow() > closes:
        return Eligibility(role=role, subject_user_id=subject_user, subject_org=subject_org,
                           reason=f"Reviews close {REVIEW_WINDOW_DAYS} days after completion.", closes_at=closes)
    return Eligibility(role=role, subject_user_id=subject_user, subject_org=subject_org, closes_at=closes)


def eligibility_ewaste(db: Session, user: User, r: EwasteRequest) -> Eligibility:
    org = db.get(Organization, r.recycler_organization_id) if r.recycler_organization_id else None
    if r.citizen_user_id == user.id:
        role, subject_user, subject_org = "citizen", None, org
    elif org is not None and org.owner_user_id == user.id:
        role, subject_user, subject_org = "recycler", r.citizen_user_id, None
    else:
        return Eligibility(role=None, reason="Only the requester and the recycler can review.")
    if r.status != EwasteStatus.COMPLETED.value or org is None:
        return Eligibility(role=role, subject_user_id=subject_user, subject_org=subject_org,
                           reason="Reviews open once the collection is completed.")
    closes = _ensure_aware(r.completed_at or r.updated_at) + timedelta(days=REVIEW_WINDOW_DAYS)
    if utcnow() > closes:
        return Eligibility(role=role, subject_user_id=subject_user, subject_org=subject_org,
                           reason=f"Reviews close {REVIEW_WINDOW_DAYS} days after completion.", closes_at=closes)
    return Eligibility(role=role, subject_user_id=subject_user, subject_org=subject_org, closes_at=closes)


def create_ewaste(db: Session, user: User, request_id: uuid.UUID, rating: int, comment: str | None, ip: str | None) -> Review:
    r = db.get(EwasteRequest, request_id)
    if r is None:
        raise AppError(404, "not_found", "Request not found.")
    e = eligibility_ewaste(db, user, r)
    if e.role is None:
        raise AppError(403, "forbidden", e.reason or "You can't review this collection.")
    if e.reason:
        raise AppError(409, "review_not_open", e.reason)
    if db.scalar(select(Review.id).where(Review.ewaste_request_id == r.id, Review.reviewer_role == e.role)):
        raise AppError(409, "already_reviewed", "You've already reviewed this collection.")
    text = (comment or "").strip()[:MAX_COMMENT] or None
    rv = Review(ewaste_request_id=r.id, reviewer_user_id=user.id, reviewer_role=e.role, rating=rating, comment=text,
                subject_user_id=e.subject_user_id, subject_organization_id=e.subject_org.id if e.subject_org else None)
    db.add(rv)
    stars = "★" * rating
    if e.role == "citizen" and e.subject_org is not None:
        notify(db, [e.subject_org.owner_user_id], "review.received", f"{e.subject_org.name} got a {rating}-star review {stars}",
               "From a citizen whose e-waste you collected.", f"/ewaste/requests/{r.id}#reviews")
    else:
        notify(db, [e.subject_user_id], "review.received", f"You got a {rating}-star review {stars}",
               "From the recycler that collected your e-waste.", f"/ewaste/requests/{r.id}#reviews")
    audit.record(db, "review.created", actor_id=user.id, entity_type="ewaste_request", entity_id=r.id,
                 details={"role": e.role, "rating": rating}, ip=ip)
    db.commit()
    return rv


def create(db: Session, user: User, donation_id: uuid.UUID, rating: int, comment: str | None, ip: str | None) -> Review:
    d = food_service._get(db, donation_id)  # noqa: SLF001
    e = eligibility(db, user, d)
    if e.role is None:
        raise AppError(403, "forbidden", e.reason or "You can't review this donation.")
    if e.reason:
        raise AppError(409, "review_not_open", e.reason)
    if db.scalar(select(Review.id).where(Review.donation_id == d.id, Review.reviewer_role == e.role)):
        raise AppError(409, "already_reviewed", "You've already reviewed this donation.")
    text = (comment or "").strip()[:MAX_COMMENT] or None
    r = Review(donation_id=d.id, reviewer_user_id=user.id, reviewer_role=e.role, rating=rating, comment=text,
               subject_user_id=e.subject_user_id, subject_organization_id=e.subject_org.id if e.subject_org else None)
    db.add(r)
    stars = "★" * rating
    if e.role == "donor" and e.subject_org is not None:
        notify(db, [e.subject_org.owner_user_id], "review.received", f"{e.subject_org.name} got a {rating}-star review {stars}",
               f"From the donor of “{d.title}”.", f"/food/donations/{d.id}#reviews")
    else:
        notify(db, [e.subject_user_id], "review.received", f"You got a {rating}-star review {stars}",
               f"From the NGO that collected “{d.title}”.", f"/food/donations/{d.id}#reviews")
    audit.record(db, "review.created", actor_id=user.id, entity_type="food_donation", entity_id=d.id,
                 details={"role": e.role, "rating": rating}, ip=ip)
    db.commit()
    return r


# --- Reading ------------------------------------------------------------------------------------
def context_title(db: Session, r: Review) -> str | None:
    if r.donation_id:
        d = db.get(FoodDonation, r.donation_id)
        return d.title if d else None
    req = db.get(EwasteRequest, r.ewaste_request_id) if r.ewaste_request_id else None
    if req is None:
        return None
    from app.services.ewaste import category_labels

    labels = category_labels(db, active_only=False)
    return "E-waste: " + ", ".join(f"{it.quantity} × {labels.get(it.confirmed_category, it.confirmed_category)}" for it in req.items[:3])


def reviewer_name(db: Session, r: Review, d: FoodDonation | None = None) -> str:
    if r.reviewer_role == "recycler":
        req = db.get(EwasteRequest, r.ewaste_request_id) if r.ewaste_request_id else None
        org = db.get(Organization, req.recycler_organization_id) if req and req.recycler_organization_id else None
        if org is not None:
            return org.name
    if r.reviewer_role == "ngo":
        d = d or db.get(FoodDonation, r.donation_id)
        accepted = food_service._accepted_request(d) if d else None  # noqa: SLF001
        org = db.get(Organization, accepted.ngo_organization_id) if accepted else None
        if org is not None:
            return org.name
    return _first_name(db, r.reviewer_user_id)


def for_donation(db: Session, d: FoodDonation) -> list[Review]:
    return list(db.scalars(select(Review).where(Review.donation_id == d.id).order_by(Review.created_at)).all())


def for_ewaste(db: Session, r: EwasteRequest) -> list[Review]:
    return list(db.scalars(select(Review).where(Review.ewaste_request_id == r.id).order_by(Review.created_at)).all())


def _in_context(stmt, context: str | None):  # type: ignore[no-untyped-def]
    """A person can be rated as a food donor and as a recycling customer; keep those apart."""
    if context == "food":
        return stmt.where(Review.donation_id.is_not(None))
    if context == "ewaste":
        return stmt.where(Review.ewaste_request_id.is_not(None))
    return stmt


def _visible(stmt):  # type: ignore[no-untyped-def]
    return stmt.where(Review.hidden_at.is_(None))


def brief_for_user(db: Session, user_id: uuid.UUID, context: str | None = None) -> Brief:
    return briefs(db, user_ids=[user_id], context=context).get(user_id, Brief(None, 0))


def brief_for_org(db: Session, org_id: uuid.UUID) -> Brief:
    return briefs(db, org_ids=[org_id]).get(org_id, Brief(None, 0))


def briefs(db: Session, user_ids: list[uuid.UUID] | None = None, org_ids: list[uuid.UUID] | None = None,
           context: str | None = None) -> dict[uuid.UUID, Brief]:
    """Average rating and count for many subjects in at most two queries."""
    out: dict[uuid.UUID, Brief] = {}
    if user_ids:
        for sid, avg, n in db.execute(_in_context(_visible(
            select(Review.subject_user_id, func.avg(Review.rating), func.count()).where(Review.subject_user_id.in_(set(user_ids)))
        ), context).group_by(Review.subject_user_id)):
            out[sid] = Brief(round(float(avg), 1), int(n))
    if org_ids:
        for sid, avg, n in db.execute(_visible(
            select(Review.subject_organization_id, func.avg(Review.rating), func.count()).where(Review.subject_organization_id.in_(set(org_ids)))
        ).group_by(Review.subject_organization_id)):
            out[sid] = Brief(round(float(avg), 1), int(n))
    return out


def summary(db: Session, *, user_id: uuid.UUID | None = None, org_id: uuid.UUID | None = None, limit: int = 20,
            context: str | None = None) -> tuple[Brief, dict[int, int], list[Review]]:
    col = Review.subject_user_id if user_id else Review.subject_organization_id
    sid = user_id or org_id
    dist = {i: 0 for i in range(1, 6)}
    for rating, n in db.execute(_in_context(_visible(select(Review.rating, func.count()).where(col == sid)), context).group_by(Review.rating)):
        dist[int(rating)] = int(n)
    total = sum(dist.values())
    avg = round(sum(k * v for k, v in dist.items()) / total, 1) if total else None
    recent = list(db.scalars(_in_context(_visible(select(Review).where(col == sid)), context)
                             .order_by(Review.created_at.desc()).limit(limit)).all())
    return Brief(avg, total), dist, recent


# --- Moderation ---------------------------------------------------------------------------------
def set_hidden(db: Session, admin: User, review_id: uuid.UUID, hidden: bool, reason: str | None, ip: str | None) -> Review:
    r = db.get(Review, review_id)
    if r is None:
        raise AppError(404, "not_found", "Review not found.")
    r.hidden_at = utcnow() if hidden else None
    r.hidden_reason = (reason or "").strip()[:300] or None if hidden else None
    audit.record(db, "review.hidden" if hidden else "review.unhidden", actor_id=admin.id, entity_type="review",
                 entity_id=r.id, details={"reason": r.hidden_reason} if hidden else None, ip=ip)
    db.commit()
    return r
