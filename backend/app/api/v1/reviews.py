"""Ratings and reviews: donor <-> NGO (food) and citizen <-> recycler (e-waste). See services/reviews.py."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_onboarded_user, require_roles
from app.core.errors import AppError
from app.db.session import get_db
from app.models.enums import Role
from app.models.food import FoodDonation
from app.models.identity import User
from app.models.organization import Organization
from app.models.review import Review
from app.schemas.food import RatingBrief
from app.services import ewaste as ewaste_service
from app.services import food as food_service
from app.services import reviews as svc
from app.services.auth import Client

router = APIRouter(tags=["reviews"])
Admin = Depends(require_roles(Role.ADMIN))


class ReviewOut(BaseModel):
    id: uuid.UUID
    rating: int
    comment: str | None
    reviewer_role: Literal["donor", "ngo", "citizen", "recycler"]
    reviewer_name: str
    context: Literal["food", "ewaste"]
    item_title: str | None = Field(default=None, description="The donation or collection the review is about")
    created_at: datetime
    mine: bool = False


class DonationReviews(BaseModel):
    your_role: Literal["donor", "ngo", "citizen", "recycler"] | None
    can_review: bool
    reason: str | None = Field(description="Why you can't review (yet), if you can't")
    closes_at: datetime | None
    subject_name: str | None = Field(description="Who you would be reviewing")
    reviews: list[ReviewOut]


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=svc.MAX_COMMENT)


class RatingSummary(BaseModel):
    subject: Literal["user", "organization"]
    name: str
    rating: RatingBrief
    distribution: dict[int, int] = Field(description="Number of visible reviews per star (1-5)")
    reviews: list[ReviewOut]


def _out(db: Session, r: Review, user: User | None = None, d: FoodDonation | None = None, title: bool = False) -> ReviewOut:
    return ReviewOut(id=r.id, rating=r.rating, comment=r.comment, reviewer_role=r.reviewer_role,  # type: ignore[arg-type]
                     reviewer_name=svc.reviewer_name(db, r, d), context="food" if r.donation_id else "ewaste",
                     item_title=svc.context_title(db, r) if title else None,
                     created_at=r.created_at, mine=user is not None and r.reviewer_user_id == user.id)


@router.get("/food/donations/{donation_id}/reviews", response_model=DonationReviews,
            summary="Reviews on a donation, and whether you can leave one")
def donation_reviews(donation_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> DonationReviews:
    d, v = food_service.get_visible(db, user, donation_id)
    e = svc.eligibility(db, user, d)
    participant = e.role is not None or v.role == "admin"
    rows = svc.for_donation(db, d) if participant else []
    mine = next((r for r in rows if e.role and r.reviewer_role == e.role), None)
    subject = e.subject_org.name if e.subject_org else (svc._first_name(db, e.subject_user_id) if e.subject_user_id else None)  # noqa: SLF001
    reason = e.reason or ("You've already reviewed this donation." if mine else None)
    return DonationReviews(
        your_role=e.role, can_review=e.role is not None and reason is None, reason=reason if e.role else None,
        closes_at=e.closes_at, subject_name=subject,  # type: ignore[arg-type]
        reviews=[_out(db, r, user, d) for r in rows if r.hidden_at is None or v.role == "admin"],
    )


@router.post("/food/donations/{donation_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED,
             summary="Rate the other side of a completed donation (once)")
def create_review(donation_id: uuid.UUID, body: ReviewIn, user: User = Depends(get_onboarded_user),
                  db: Session = Depends(get_db), client: Client = Depends(get_client)) -> ReviewOut:
    r = svc.create(db, user, donation_id, body.rating, body.comment, client.ip)
    return _out(db, r, user)


@router.get("/ewaste/requests/{request_id}/reviews", response_model=DonationReviews,
            summary="Reviews on an e-waste collection, and whether you can leave one")
def ewaste_reviews(request_id: uuid.UUID, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> DonationReviews:
    r, role = ewaste_service.get_visible(db, user, request_id)
    e = svc.eligibility_ewaste(db, user, r)
    rows = svc.for_ewaste(db, r)
    mine = next((x for x in rows if e.role and x.reviewer_role == e.role), None)
    subject = e.subject_org.name if e.subject_org else (svc._first_name(db, e.subject_user_id) if e.subject_user_id else None)  # noqa: SLF001
    reason = e.reason or ("You've already reviewed this collection." if mine else None)
    return DonationReviews(
        your_role=e.role, can_review=e.role is not None and reason is None, reason=reason if e.role else None,
        closes_at=e.closes_at, subject_name=subject,  # type: ignore[arg-type]
        reviews=[_out(db, x, user) for x in rows if x.hidden_at is None or role == "admin"],
    )


@router.post("/ewaste/requests/{request_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED,
             summary="Rate the other side of a completed e-waste collection (once)")
def create_ewaste_review(request_id: uuid.UUID, body: ReviewIn, user: User = Depends(get_onboarded_user),
                         db: Session = Depends(get_db), client: Client = Depends(get_client)) -> ReviewOut:
    ewaste_service.get_visible(db, user, request_id)  # 404 for people who aren't part of it
    return _out(db, svc.create_ewaste(db, user, request_id, body.rating, body.comment, client.ip), user)


@router.get("/reviews/users/{user_id}", response_model=RatingSummary,
            summary="A person's rating and recent reviews (as a food donor and/or e-waste requester)")
def user_reviews(user_id: uuid.UUID, context: Literal["food", "ewaste"] | None = None,
                 _: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> RatingSummary:
    if db.get(User, user_id) is None:
        raise AppError(404, "not_found", "Not found.")
    brief, dist, rows = svc.summary(db, user_id=user_id, context=context)
    return RatingSummary(subject="user", name=svc._first_name(db, user_id), rating=RatingBrief(**brief.__dict__),  # noqa: SLF001
                         distribution=dist, reviews=[_out(db, r, title=True) for r in rows])


@router.get("/reviews/organizations/{org_id}", response_model=RatingSummary, summary="An NGO's or recycler's rating and recent reviews")
def org_reviews(org_id: uuid.UUID, _: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> RatingSummary:
    org = db.get(Organization, org_id)
    if org is None:
        raise AppError(404, "not_found", "Not found.")
    brief, dist, rows = svc.summary(db, org_id=org_id)
    return RatingSummary(subject="organization", name=org.name, rating=RatingBrief(**brief.__dict__),
                         distribution=dist, reviews=[_out(db, r, title=True) for r in rows])


# --- Admin moderation ---------------------------------------------------------------------------
class AdminReview(ReviewOut):
    subject_name: str
    hidden_at: datetime | None
    hidden_reason: str | None
    donation_id: uuid.UUID | None
    ewaste_request_id: uuid.UUID | None


class ReviewStats(BaseModel):
    total: int
    average: float | None
    hidden: int
    low: int = Field(description="Visible reviews of 1 or 2 stars")
    food: int
    ewaste: int


class AdminReviewList(BaseModel):
    items: list[AdminReview]
    stats: ReviewStats | None = None


class HideIn(BaseModel):
    hidden: bool
    reason: str | None = Field(default=None, max_length=300)


def _admin_out(db: Session, r: Review) -> AdminReview:
    base = _out(db, r, title=True)
    if r.subject_organization_id:
        org = db.get(Organization, r.subject_organization_id)
        subject = org.name if org else "Organization"
    else:
        subject = svc._first_name(db, r.subject_user_id)  # noqa: SLF001
    return AdminReview(**base.model_dump(), subject_name=subject, hidden_at=r.hidden_at, hidden_reason=r.hidden_reason,
                       donation_id=r.donation_id, ewaste_request_id=r.ewaste_request_id)


@router.get("/admin/reviews", response_model=AdminReviewList, summary="All reviews, newest first (admin)")
def admin_reviews(hidden: bool | None = None, max_rating: int | None = Query(default=None, ge=1, le=5),
                  context: Literal["food", "ewaste"] | None = None,
                  limit: int = Query(default=100, ge=1, le=200), _: User = Admin, db: Session = Depends(get_db)) -> AdminReviewList:
    visible = Review.hidden_at.is_(None)
    total, avg, hidden_n, low, food_n, ew_n = db.execute(select(
        func.count(Review.id),
        func.avg(case((visible, Review.rating))),
        func.count(Review.hidden_at),
        func.count(case((visible & (Review.rating <= 2), 1))),
        func.count(Review.donation_id),
        func.count(Review.ewaste_request_id),
    )).one()
    stats = ReviewStats(total=total, average=round(float(avg), 2) if avg is not None else None, hidden=hidden_n,
                        low=low, food=food_n, ewaste=ew_n)
    stmt = select(Review)
    if context == "food":
        stmt = stmt.where(Review.donation_id.is_not(None))
    elif context == "ewaste":
        stmt = stmt.where(Review.ewaste_request_id.is_not(None))
    if hidden is not None:
        stmt = stmt.where(Review.hidden_at.is_not(None) if hidden else Review.hidden_at.is_(None))
    if max_rating is not None:
        stmt = stmt.where(Review.rating <= max_rating)
    rows = db.scalars(stmt.order_by(Review.created_at.desc()).limit(limit)).all()
    return AdminReviewList(items=[_admin_out(db, r) for r in rows], stats=stats)


@router.post("/admin/reviews/{review_id}/visibility", response_model=AdminReview, summary="Hide or show a review (admin)")
def admin_hide(review_id: uuid.UUID, body: HideIn, admin: User = Admin, db: Session = Depends(get_db),
               client: Client = Depends(get_client)) -> AdminReview:
    return _admin_out(db, svc.set_hidden(db, admin, review_id, body.hidden, body.reason, client.ip))
