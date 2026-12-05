"""History: everything a person took part in, with who was involved.

Also provides the "by whom" names used in donation and collection timelines.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.ewaste import EwasteRequest
from app.models.food import FoodDonation, FoodPickup, FoodRequest, RequestStatus
from app.models.identity import Profile, User
from app.models.organization import Organization
from app.models.review import Review
from app.services import uploads


def actor_names(db: Session, actor_ids: set[uuid.UUID | None], orgs: list[Organization | None]) -> dict[uuid.UUID, str]:
    """Display name per actor: the organization they act for (if they own one of ``orgs``), else their name."""
    ids = {a for a in actor_ids if a}
    if not ids:
        return {}
    names = {uid: (name or "A member") for uid, name in db.execute(select(Profile.user_id, Profile.full_name).where(Profile.user_id.in_(ids)))}
    for org in orgs:
        if org is not None and org.owner_user_id in ids:
            names[org.owner_user_id] = org.name
    return names


def _name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    return db.scalar(select(Profile.full_name).where(Profile.user_id == user_id)) or "A member"


# --- History listing ----------------------------------------------------------------------------
class Entry:
    def __init__(self, **kw):  # type: ignore[no-untyped-def]
        self.__dict__.update(kw)


def _people(db: Session, pairs: list[tuple[str, str | None]]) -> list[dict[str, str]]:
    return [{"label": label, "name": name} for label, name in pairs if name]


def _food_entry(db: Session, d: FoodDonation, files: dict[uuid.UUID, object], user: User | None = None) -> Entry:
    acc = next((r for r in d.requests if r.status == RequestStatus.ACCEPTED.value), None)
    ngo = db.get(Organization, acc.ngo_organization_id) if acc else None
    biz = db.get(Organization, d.organization_id) if d.organization_id else None
    assignee = d.pickup.assignee_user_id if d.pickup else None
    role = None
    if user is not None:
        if d.donor_user_id == user.id:
            role = "donor"
        elif ngo is not None and ngo.owner_user_id == user.id:
            role = "ngo"
        else:
            role = "collector"
    collector = None
    if assignee:
        collector = f"{ngo.name} team" if ngo is not None and assignee == ngo.owner_user_id else _name(db, assignee)
    people = _people(db, [
        ("Donated by", biz.name if biz else _name(db, d.donor_user_id)),
        ("Received by", ngo.name if ngo else None),
        ("Collected by", collector),
    ])
    _remember(db, d.photo_file_id, files)
    return Entry(
        kind="food", id=d.id, title=d.title, subtitle=f"{d.quantity:g} {d.quantity_unit} · {d.city}", status=d.status,
        your_role=role, people=people, link=f"/food/donations/{d.id}", image=d.photo_file_id,
        date=d.completed_at or d.updated_at or d.created_at, completed=d.status == "completed",
        picked_up_at=d.pickup.picked_up_at if d.pickup else None, delivered_at=d.pickup.delivered_at if d.pickup else None,
    )


def _ewaste_entry(db: Session, r: EwasteRequest, labels: dict[str, str], files: dict[uuid.UUID, object],
                  user: User | None = None) -> Entry:
    org = db.get(Organization, r.recycler_organization_id) if r.recycler_organization_id else None
    role = None if user is None else ("citizen" if r.citizen_user_id == user.id else "recycler")
    what = ", ".join(f"{it.quantity} × {labels.get(it.confirmed_category, it.confirmed_category)}" for it in r.items[:3])
    people = _people(db, [
        ("Requested by", _name(db, r.citizen_user_id)),
        ("Recycler", org.name if org else None),
        ("Collected by", r.pickup.collector_name if r.pickup and r.pickup.collector_name else (org.name if org and r.pickup else None)),
    ])
    first = r.items[0] if r.items else None
    _remember(db, first.photo_file_id if first else None, files)
    weight = f" · {r.received_weight_kg:g} kg received" if r.received_weight_kg else ""
    return Entry(
        kind="ewaste", id=r.id, title=what or "E-waste collection", subtitle=f"{r.city}{weight}", status=r.status,
        your_role=role, people=people, link=f"/ewaste/requests/{r.id}", image=first.photo_file_id if first else None,
        date=r.completed_at or r.updated_at or r.created_at, completed=r.status == "completed",
        picked_up_at=r.pickup.picked_up_at if r.pickup else None, delivered_at=None,
    )


def _remember(db: Session, file_id: uuid.UUID | None, files: dict[uuid.UUID, object]) -> None:
    if file_id is None or file_id in files:
        return
    from app.models.files import StoredFile

    f = db.get(StoredFile, file_id)
    if f is not None:
        files[file_id] = f


def _finish(entries: list[Entry], files: dict[uuid.UUID, object], limit: int) -> list[Entry]:
    signed = uploads.view_urls(list(files.values()))  # type: ignore[arg-type]
    for e in entries:
        e.image_url = signed.get(e.image) if e.image else None

    def _key(e: Entry) -> datetime:
        return e.date if e.date.tzinfo else e.date.replace(tzinfo=UTC)

    entries.sort(key=_key, reverse=True)
    return entries[:limit]


def history(db: Session, user: User, kind: str | None = None, limit: int = 100) -> list[Entry]:
    """Donations and collections the user took part in, newest first.

    Roles: donor, receiving NGO (owner), person who collected the food,
    e-waste requester, recycler (owner). Each entry names the others involved.
    """
    entries: list[Entry] = []
    files: dict[uuid.UUID, object] = {}

    if kind in (None, "food"):
        ngo_ids = [o.id for o in user.organizations if o.kind == "ngo"]
        accepted_for_me = select(FoodRequest.donation_id).where(
            FoodRequest.ngo_organization_id.in_(ngo_ids), FoodRequest.status == RequestStatus.ACCEPTED.value)
        collected_by_me = select(FoodPickup.donation_id).where(FoodPickup.assignee_user_id == user.id)
        conds = [FoodDonation.donor_user_id == user.id, FoodDonation.id.in_(collected_by_me)]
        if ngo_ids:
            conds.append(FoodDonation.id.in_(accepted_for_me))
        rows = db.scalars(select(FoodDonation).where(or_(*conds), FoodDonation.status != "draft")
                          .options(selectinload(FoodDonation.requests), selectinload(FoodDonation.pickup))
                          .order_by(FoodDonation.created_at.desc()).limit(limit)).all()
        entries += [_food_entry(db, d, files, user) for d in rows]

    if kind in (None, "ewaste"):
        from app.services.ewaste import category_labels

        labels = category_labels(db, active_only=False)
        rec_ids = [o.id for o in user.organizations if o.kind == "recycler"]
        cond = EwasteRequest.citizen_user_id == user.id
        if rec_ids:
            cond = cond | EwasteRequest.recycler_organization_id.in_(rec_ids)
        reqs = db.scalars(select(EwasteRequest).where(cond).options(selectinload(EwasteRequest.items), selectinload(EwasteRequest.pickup))
                          .order_by(EwasteRequest.created_at.desc()).limit(limit)).all()
        entries += [_ewaste_entry(db, r, labels, files, user) for r in reqs]

    # Which completed items has the user already reviewed?
    reviewed = set()
    for did, eid in db.execute(select(Review.donation_id, Review.ewaste_request_id).where(Review.reviewer_user_id == user.id)):
        reviewed.add(did or eid)
    for e in entries:
        e.reviewed = e.id in reviewed
        e.can_rate = e.completed and not e.reviewed and e.your_role in ("donor", "ngo", "citizen", "recycler")
    return _finish(entries, files, limit)


ROLE_NAMES = {"donor": "Donor", "ngo": "NGO", "citizen": "Requester", "recycler": "Recycler"}


def platform(db: Session, kind: str | None = None, completed_only: bool = False, limit: int = 100) -> list[Entry]:
    """Every donation and collection on the platform (admin), with the ratings each side gave."""
    entries: list[Entry] = []
    files: dict[uuid.UUID, object] = {}
    if kind in (None, "food"):
        stmt = select(FoodDonation).where(FoodDonation.status != "draft")
        if completed_only:
            stmt = stmt.where(FoodDonation.status == "completed")
        rows = db.scalars(stmt.options(selectinload(FoodDonation.requests), selectinload(FoodDonation.pickup))
                          .order_by(FoodDonation.created_at.desc()).limit(limit)).all()
        entries += [_food_entry(db, d, files) for d in rows]
    if kind in (None, "ewaste"):
        from app.services.ewaste import category_labels

        labels = category_labels(db, active_only=False)
        stmt = select(EwasteRequest)
        if completed_only:
            stmt = stmt.where(EwasteRequest.status == "completed")
        reqs = db.scalars(stmt.options(selectinload(EwasteRequest.items), selectinload(EwasteRequest.pickup))
                          .order_by(EwasteRequest.created_at.desc()).limit(limit)).all()
        entries += [_ewaste_entry(db, r, labels, files) for r in reqs]

    ids = [e.id for e in entries]
    ratings: dict[uuid.UUID, list[dict[str, object]]] = {}
    if ids:
        for rv in db.scalars(select(Review).where(or_(Review.donation_id.in_(ids), Review.ewaste_request_id.in_(ids)))
                             .order_by(Review.created_at)):
            ratings.setdefault(rv.donation_id or rv.ewaste_request_id, []).append(  # type: ignore[arg-type]
                {"by": ROLE_NAMES.get(rv.reviewer_role, rv.reviewer_role), "rating": rv.rating, "hidden": rv.hidden_at is not None})
    for e in entries:
        e.ratings = ratings.get(e.id, [])
        e.reviewed = False
        e.can_rate = False
    return _finish(entries, files, limit)
