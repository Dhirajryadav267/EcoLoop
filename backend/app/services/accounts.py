"""Account deletion with a 30-day restore window, then permanent erasure.

Soft delete: the account can't sign in, all sessions are revoked, its Google
link is released (so that Google identity is free to be used again), and its
open listings and requests are cancelled. Restore within RESTORE_DAYS brings
the account back (email, password, roles, organizations). After that,
``purge_due`` erases the user row and everything that cascades from it;
anonymous impact records are kept so platform totals stay correct.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import as_utc, utcnow
from app.models.auth_support import EmailVerificationToken, PasswordResetToken
from app.models.ewaste import EwasteRequest, EwasteStatus
from app.models.food import DonationStatus, FoodDonation, FoodRequest, ImpactRecord, RequestStatus
from app.models.identity import OAuthAccount, User
from app.models.notification import Notification
from app.models.organization import Organization
from app.services import audit
from app.services.auth import revoke_all_sessions

RESTORE_DAYS = 30
OPEN_FOOD = [DonationStatus.DRAFT, DonationStatus.AVAILABLE, DonationStatus.REQUESTED, DonationStatus.ACCEPTED,
             DonationStatus.PICKUP_ASSIGNED]
OPEN_EWASTE = [EwasteStatus.REQUESTED, EwasteStatus.AI_CLASSIFIED, EwasteStatus.USER_CONFIRMED, EwasteStatus.MATCHED,
               EwasteStatus.REJECTED, EwasteStatus.ACCEPTED, EwasteStatus.PICKUP_SCHEDULED]


def purge_date(user: User) -> datetime | None:
    return as_utc(user.deleted_at) + timedelta(days=RESTORE_DAYS) if user.deleted_at else None


def soft_delete(db: Session, user: User, actor_id: uuid.UUID | None, by_self: bool, reason: str | None, ip: str | None) -> None:
    if user.deleted_at is not None:
        raise AppError(409, "already_deleted", "This account is already deleted.")
    now = utcnow()
    user.deleted_at, user.deleted_by_self = now, by_self
    revoke_all_sessions(db, user.id)
    db.execute(delete(OAuthAccount).where(OAuthAccount.user_id == user.id))
    note = "The account that listed this was deleted."
    db.execute(update(FoodDonation).where(FoodDonation.donor_user_id == user.id,
                                          FoodDonation.status.in_([s.value for s in OPEN_FOOD]))
               .values(status=DonationStatus.CANCELLED.value, status_note=note))
    org_ids = list(db.scalars(select(Organization.id).where(Organization.owner_user_id == user.id)))
    if org_ids:
        db.execute(update(FoodRequest).where(FoodRequest.ngo_organization_id.in_(org_ids),
                                             FoodRequest.status == RequestStatus.PENDING.value)
                   .values(status=RequestStatus.WITHDRAWN.value, decided_at=now))
    db.execute(update(EwasteRequest).where(EwasteRequest.citizen_user_id == user.id,
                                           EwasteRequest.status.in_([s.value for s in OPEN_EWASTE]))
               .values(status=EwasteStatus.CANCELLED.value, status_note=note))
    audit.record(db, "account.deleted", actor_id=actor_id, entity_type="user", entity_id=user.id,
                 details={"by_self": by_self, "reason": reason}, ip=ip)


def restore(db: Session, user: User, actor_id: uuid.UUID | None, ip: str | None) -> None:
    if user.deleted_at is None:
        raise AppError(409, "not_deleted", "This account isn't deleted.")
    if purge_date(user) <= utcnow():  # type: ignore[operator]
        raise AppError(410, "restore_window_passed", "The 30-day restore window has passed.")
    user.deleted_at, user.deleted_by_self = None, False
    audit.record(db, "account.restored", actor_id=actor_id, entity_type="user", entity_id=user.id, ip=ip)


def purge_due(db: Session) -> int:
    """Permanently erase accounts deleted more than RESTORE_DAYS ago."""
    cutoff = utcnow() - timedelta(days=RESTORE_DAYS)
    ids = list(db.scalars(select(User.id).where(User.deleted_at.is_not(None), User.deleted_at <= cutoff)))
    if not ids:
        return 0
    # Impact records stay (anonymous) so platform totals remain correct.
    db.execute(update(ImpactRecord).where(ImpactRecord.donor_user_id.in_(ids)).values(donor_user_id=None))
    for model, column in ((Notification, Notification.user_id), (PasswordResetToken, PasswordResetToken.user_id),
                          (EmailVerificationToken, EmailVerificationToken.user_id)):
        db.execute(delete(model).where(column.in_(ids)))
    org_ids = list(db.scalars(select(Organization.id).where(Organization.owner_user_id.in_(ids))))
    if org_ids:
        db.execute(update(ImpactRecord).where(ImpactRecord.organization_id.in_(org_ids)).values(organization_id=None))
        db.execute(update(EwasteRequest).where(EwasteRequest.recycler_organization_id.in_(org_ids))
                   .values(recycler_organization_id=None))
        db.execute(delete(FoodRequest).where(or_(FoodRequest.ngo_organization_id.in_(org_ids))))
    db.execute(delete(User).where(User.id.in_(ids)))  # cascades: profile, roles, orgs, donations, requests, tokens
    for uid in ids:
        audit.record(db, "account.purged", entity_type="user", entity_id=uid)
    db.commit()
    return len(ids)
