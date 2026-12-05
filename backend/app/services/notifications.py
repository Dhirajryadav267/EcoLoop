"""In-app notifications, and the (account-only) email outbox.

Policy: everything about donations, collections, pickups and partners is an
**in-app** notification. Email is reserved for account matters (confirming the
email address, password reset, password changed), which keeps well within free
SMTP sending limits.

``notify`` adds rows inside the caller's transaction, so a notification exists
exactly when the change it describes was committed. Emails are put in a
per-request outbox and sent after the HTTP response (see app.main), so users
never wait for SMTP.
"""

from __future__ import annotations

import contextvars
import logging
import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import utcnow
from app.models.catalog import OrganizationKind, VerificationStatus
from app.models.enums import Role
from app.models.identity import User, UserRole
from app.models.notification import Notification
from app.models.organization import Organization
from app.services.email import send_email
from app.services.geo import bounding_box, haversine_km

logger = logging.getLogger(__name__)

# A list (not a flag) so that endpoints running in a worker thread with a
# copied context still append to the same object the middleware created.
_outbox: contextvars.ContextVar[list[tuple[str, str, str]] | None] = contextvars.ContextVar("email_outbox", default=None)


def start_outbox() -> tuple[list[tuple[str, str, str]], contextvars.Token]:
    box: list[tuple[str, str, str]] = []
    return box, _outbox.set(box)


def end_outbox(token: contextvars.Token) -> None:
    _outbox.reset(token)


def send_all(box: list[tuple[str, str, str]]) -> None:
    for to, subject, body in box:
        send_email(to, subject, body)


def queue_email(to: str, subject: str, body: str) -> None:
    """Send after the response when inside a request; immediately otherwise."""
    if not get_settings().smtp_configured:
        logger.info("Email not sent (SMTP not configured)", extra={"subject": subject})
        return
    box = _outbox.get()
    if box is None:
        send_email(to, subject, body)
    else:
        box.append((to, subject, body))


def notify(db: Session, user_ids: Iterable[uuid.UUID | None], kind: str, title: str, body: str | None = None,
           link: str | None = None, email: bool = False) -> None:
    """In-app notification for each user. ``email=True`` is for account
    matters only (password changes and the like)."""
    settings = get_settings()
    for user_id in {u for u in user_ids if u}:
        db.add(Notification(user_id=user_id, kind=kind, title=title[:200], body=body, link=link,
                            email_status="queued" if email and settings.smtp_configured else "none"))
        if email:
            address = db.scalar(select(User.email).where(User.id == user_id))
            if address:
                url = f"{settings.FRONTEND_URL.rstrip('/')}{link or ''}"
                queue_email(address, f"EcoLoop: {title}", f"{body or ''}\n\n{url}".strip())


def org_owner(db: Session, org_id: uuid.UUID | None) -> uuid.UUID | None:
    if org_id is None:
        return None
    org = db.get(Organization, org_id)
    return org.owner_user_id if org else None


def admin_ids(db: Session) -> list[uuid.UUID]:
    return list(db.scalars(select(UserRole.user_id).where(UserRole.role == Role.ADMIN.value)))


def nearby_ngo_owners(db: Session, lat: float, lon: float, category: str, exclude: uuid.UUID) -> list[uuid.UUID]:
    """Owners of verified NGOs whose service area covers a point and who accept the category."""
    lat0, lat1, lon0, lon1 = bounding_box(lat, lon, 200)
    orgs = db.scalars(select(Organization).where(
        Organization.kind == OrganizationKind.NGO.value,
        Organization.verification_status == VerificationStatus.VERIFIED.value,
        Organization.latitude.between(lat0, lat1), Organization.longitude.between(lon0, lon1),
        Organization.owner_user_id != exclude,
    )).all()
    return [o.owner_user_id for o in orgs
            if haversine_km(lat, lon, o.latitude, o.longitude) <= (o.service_radius_km or 10)
            and (not o.accepted_food_categories or category in o.accepted_food_categories)]


def mark_read(db: Session, user: User, notification_id: uuid.UUID | None) -> int:
    stmt = select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if notification_id is not None:
        stmt = stmt.where(Notification.id == notification_id)
    rows = db.scalars(stmt).all()
    now = utcnow()
    for n in rows:
        n.read_at = now
    db.commit()
    return len(rows)
