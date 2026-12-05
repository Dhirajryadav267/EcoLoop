"""E-waste collection business rules.

Lifecycle (request.status) and who may move it:

    (citizen submits)  REQUESTED → AI_CLASSIFIED (if any photo was classified) → USER_CONFIRMED
    USER_CONFIRMED / REJECTED ──citizen chooses an eligible recycler──▶ MATCHED
    MATCHED ──recycler accepts──▶ ACCEPTED        MATCHED ──recycler declines──▶ REJECTED
    ACCEPTED ──recycler schedules──▶ PICKUP_SCHEDULED (can be rescheduled)
    PICKUP_SCHEDULED ──▶ PICKED_UP ──▶ RECEIVED_BY_RECYCLER (weight recorded)
        ──▶ PROCESSING ──▶ RECYCLED ──▶ COMPLETED (impact record)      [all by the recycler]
    anything before PICKED_UP ──citizen cancels──▶ CANCELLED

The AI's suggested category and the user's confirmed category are stored
separately; the suggestion is copied from the server-side prediction log,
never from client input.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import as_utc, utcnow
from app.ml import classifier
from app.models.catalog import OrganizationKind, VerificationStatus
from app.models.enums import Role
from app.models.ewaste import (
    ACTIVE_RECYCLER_STATUSES,
    AiPredictionLog,
    EwasteCategoryRow,
    EwasteItem,
    EwastePickup,
    EwasteRequest,
    EwasteStatus,
    PredictionStatus,
)
from app.models.files import FilePurpose, StoredFile
from app.models.food import ImpactRecord
from app.models.identity import User
from app.models.organization import Organization
from app.models.system import AuditLog, SystemSetting
from app.schemas.ewaste import (
    CandidateOut,
    ClassificationOut,
    EwastePickupOut,
    EwasteRequestCreate,
    EwasteRequestOut,
    EwasteSummary,
    ItemOut,
    RecordReceipt,
    RecyclerMatch,
    SchedulePickup,
)
from app.schemas.food import Party, RatingBrief, TimelineEvent
from app.schemas.onboarding import LocationOut
from app.services import audit, rate_limit, storage, uploads
from app.services.notifications import notify, org_owner
from app.services.auth import Client, load_user
from app.services.geo import approximate, haversine_km
from app.services.serializers import LOCATION_FIELDS

ENTITY = "ewaste_request"
DEFAULT_WEIGHTS = {"distance": 0.5, "capacity": 0.2, "load": 0.3}
CANCELLABLE = {EwasteStatus.REQUESTED, EwasteStatus.AI_CLASSIFIED, EwasteStatus.USER_CONFIRMED,
               EwasteStatus.MATCHED, EwasteStatus.REJECTED, EwasteStatus.ACCEPTED, EwasteStatus.PICKUP_SCHEDULED}
RECYCLER_STEPS = {
    "picked-up": (EwasteStatus.PICKUP_SCHEDULED, EwasteStatus.PICKED_UP),
    "processing": (EwasteStatus.RECEIVED_BY_RECYCLER, EwasteStatus.PROCESSING),
    "recycled": (EwasteStatus.PROCESSING, EwasteStatus.RECYCLED),
    "complete": (EwasteStatus.RECYCLED, EwasteStatus.COMPLETED),
}


def _err(status: int, code: str, message: str) -> AppError:
    return AppError(status, code, message)


def _not_found() -> AppError:
    return _err(404, "not_found", "Collection request not found.")


def category_labels(db: Session, active_only: bool = True) -> dict[str, str]:
    stmt = select(EwasteCategoryRow).order_by(EwasteCategoryRow.sort_order)
    if active_only:
        stmt = stmt.where(EwasteCategoryRow.is_active.is_(True))
    return {r.slug: r.label for r in db.scalars(stmt)}


# --- Classification ------------------------------------------------------------------
MESSAGES = {
    "ok": "Suggested from your photo. Please check it and correct it if needed.",
    "low_confidence": "The photo wasn't clear enough for a confident suggestion. Please choose the category.",
    "unavailable": "Photo suggestions aren't available right now. Please choose the category.",
    "error": "We couldn't get a suggestion for this photo. Please choose the category.",
}


def classify_photo(db: Session, user: User, file_id: uuid.UUID, client: Client) -> ClassificationOut:
    settings = get_settings()
    file = uploads.require_ready_file(db, user, file_id, FilePurpose.EWASTE_PHOTO)
    rate_limit.hit(db, f"classify:user:{user.id}", limit=30, window_seconds=3600)
    labels = category_labels(db)

    prediction: classifier.Prediction
    if not settings.nvidia_vision_configured:
        prediction = classifier.Prediction(provider="none", model_version=None, status="unavailable")
    else:
        try:
            data = storage.download(file.storage_key, settings.MAX_UPLOAD_BYTES)
        except AppError:
            data = None
        prediction = (
            classifier.classify(data, file.content_type or "image/jpeg", labels)
            if data else classifier.Prediction(provider="nvidia", model_version=settings.NVIDIA_VISION_MODEL,
                                               status="error", error="file_unavailable")
        )

    best = prediction.best
    log = AiPredictionLog(
        user_id=user.id, file_id=file.id, provider=prediction.provider, model_version=prediction.model_version,
        status=prediction.status, predicted_category=best.category if best else None,
        confidence=best.likelihood if best else None,
        top_predictions=[{"category": c.category, "likelihood": c.likelihood} for c in prediction.top] or None,
        latency_ms=prediction.latency_ms, error=prediction.error,
    )
    db.add(log)
    db.commit()
    return ClassificationOut(
        prediction_id=log.id, status=log.status, provider=log.provider, model_version=log.model_version,
        predicted_category=log.predicted_category if log.status == PredictionStatus.OK.value else None,
        confidence=log.confidence,
        top=[CandidateOut(category=c.category, label=labels.get(c.category, c.category), likelihood=c.likelihood) for c in prediction.top],
        requires_manual_selection=log.status != PredictionStatus.OK.value,
        threshold=settings.EWASTE_CONFIDENCE_THRESHOLD, created_at=log.created_at, message=MESSAGES[log.status],
        error_code=log.error,
    )


# --- Citizen -------------------------------------------------------------------------------
def create_request(db: Session, user: User, body: EwasteRequestCreate, client: Client) -> EwasteRequest:
    if Role.CITIZEN not in user.role_set:
        raise _err(403, "forbidden", "Only citizen accounts can request e-waste collection.")
    if as_utc(body.preferred_to) <= utcnow():
        raise _err(422, "invalid_window", "The preferred pickup window must end in the future.")
    labels = category_labels(db)
    req = EwasteRequest(citizen_user_id=user.id, status=EwasteStatus.REQUESTED.value,
                        preferred_from=body.preferred_from, preferred_to=body.preferred_to, notes=body.notes)
    for f in LOCATION_FIELDS:
        setattr(req, f, getattr(body.pickup_location, f))

    used_ai = False
    for i, item in enumerate(body.items):
        if item.confirmed_category not in labels:
            raise _err(422, "invalid_category", "Choose a valid category for every item.")
        if item.photo_file_id:
            uploads.require_ready_file(db, user, item.photo_file_id, FilePurpose.EWASTE_PHOTO)
        ai_cat = ai_conf = None
        if item.prediction_id:
            log = db.get(AiPredictionLog, item.prediction_id)
            if log is None or log.user_id != user.id or (item.photo_file_id and log.file_id != item.photo_file_id):
                raise _err(422, "invalid_prediction", "That photo suggestion doesn't belong to this item.")
            if log.predicted_category:
                ai_cat, ai_conf, used_ai = log.predicted_category, log.confidence, True
        req.items.append(EwasteItem(
            position=i, photo_file_id=item.photo_file_id, ai_prediction_id=item.prediction_id,
            ai_predicted_category=ai_cat, ai_confidence=ai_conf, confirmed_category=item.confirmed_category,
            description=item.description, quantity=item.quantity, approx_weight_kg=item.approx_weight_kg,
            condition=item.condition.value,
        ))
    db.add(req)
    db.flush()
    audit.record(db, "ewaste.requested", actor_id=user.id, entity_type=ENTITY, entity_id=req.id, ip=client.ip)
    if used_ai:
        audit.record(db, "ewaste.ai_classified", actor_id=user.id, entity_type=ENTITY, entity_id=req.id, ip=client.ip)
    corrected = sum(1 for it in req.items if it.ai_predicted_category and it.ai_predicted_category != it.confirmed_category)
    audit.record(db, "ewaste.user_confirmed", actor_id=user.id, entity_type=ENTITY, entity_id=req.id,
                 details={"items": len(req.items), "ai_corrected": corrected}, ip=client.ip)
    req.status = EwasteStatus.USER_CONFIRMED.value
    db.commit()
    return req


def _get(db: Session, request_id: uuid.UUID, lock: bool = False) -> EwasteRequest:
    stmt = select(EwasteRequest).where(EwasteRequest.id == request_id).options(
        selectinload(EwasteRequest.items), selectinload(EwasteRequest.pickup))
    if lock:
        stmt = stmt.with_for_update()
    req = db.scalar(stmt)
    if req is None:
        raise _not_found()
    return req


def _status(r: EwasteRequest) -> EwasteStatus:
    return EwasteStatus(r.status)


def _owned(db: Session, user: User, request_id: uuid.UUID, lock: bool = False) -> EwasteRequest:
    r = _get(db, request_id, lock)
    if r.citizen_user_id != user.id:
        raise _not_found()
    return r


def _weights(db: Session) -> dict[str, float]:
    row = db.get(SystemSetting, "ewaste_matching_weights")
    w = dict(DEFAULT_WEIGHTS)
    if row and isinstance(row.value, dict):
        w.update({k: float(v) for k, v in row.value.items() if k in DEFAULT_WEIGHTS})
    total = sum(w.values()) or 1.0
    return {k: v / total for k, v in w.items()}


def _estimated_weight(r: EwasteRequest) -> float | None:
    weights = [it.approx_weight_kg * it.quantity for it in r.items if it.approx_weight_kg]
    return round(sum(weights), 2) if weights else None


def recycler_matches(db: Session, user: User, request_id: uuid.UUID) -> list[RecyclerMatch]:
    """Rank verified recyclers. Deterministic, no AI.

    Eligible = verified, request inside its collection radius, accepts every
    category in the request. Score = weighted sum of distance (1 - d/radius),
    capacity (fit of the estimated weight into monthly capacity; 0.5 if
    unknown) and load (1 / (1 + active collections)).
    """
    r = _get(db, request_id)
    if r.citizen_user_id != user.id and Role.ADMIN not in user.role_set:
        raise _not_found()
    labels = category_labels(db, active_only=False)
    needed = {it.confirmed_category for it in r.items}
    weight = _estimated_weight(r)
    w = _weights(db)
    load = dict(db.execute(
        select(EwasteRequest.recycler_organization_id, func.count())
        .where(EwasteRequest.status.in_([s.value for s in ACTIVE_RECYCLER_STATUSES]))
        .group_by(EwasteRequest.recycler_organization_id)
    ).all())
    orgs = db.scalars(select(Organization).where(
        Organization.kind == OrganizationKind.RECYCLER.value,
        Organization.verification_status == VerificationStatus.VERIFIED.value,
        Organization.owner_user_id != user.id,
    )).all()
    out = []
    for org in orgs:
        radius = org.service_radius_km or 25
        dist = haversine_km(r.latitude, r.longitude, org.latitude, org.longitude)
        if dist > max(radius * 2, 50):
            continue  # too far to be worth listing at all
        accepted = set(org.accepted_ewaste_categories or [])
        missing = sorted(needed - accepted)
        in_range = dist <= radius
        reasons = [f"{dist:.1f} km away" + (f" (within its {radius:g} km area)" if in_range else f" (outside its {radius:g} km area)")]
        reasons.append("Accepts all your items" if not missing else f"Doesn't accept: {', '.join(labels.get(m, m) for m in missing)}")
        capacity = 0.5
        if weight and org.monthly_capacity_kg:
            capacity = min(1.0, org.monthly_capacity_kg / (weight * 20))  # room for ~20 similar collections a month
            reasons.append(f"Capacity {org.monthly_capacity_kg:g} kg/month")
        active = int(load.get(org.id, 0))
        reasons.append("No collections in progress" if active == 0 else f"{active} collection(s) in progress")
        score = w["distance"] * max(0.0, 1 - dist / radius) + w["capacity"] * capacity + w["load"] / (1 + active)
        out.append(RecyclerMatch(organization_id=org.id, name=org.name, city=org.city, distance_km=round(dist, 1),
                                 score=round(score, 3), eligible=in_range and not missing, reasons=reasons,
                                 missing_categories=missing))
    out.sort(key=lambda m: (not m.eligible, -m.score, m.distance_km))
    out = out[:15]
    from app.services import reviews

    rated = reviews.briefs(db, org_ids=[m.organization_id for m in out])
    for m in out:
        b = rated.get(m.organization_id)
        m.rating = RatingBrief(average=b.average, count=b.count) if b else RatingBrief()
    return out


def choose_recycler(db: Session, user: User, request_id: uuid.UUID, org_id: uuid.UUID, client: Client) -> EwasteRequest:
    r = _owned(db, user, request_id, lock=True)
    if _status(r) not in {EwasteStatus.USER_CONFIRMED, EwasteStatus.REJECTED}:
        raise _err(409, "invalid_transition", "A recycler can't be chosen for this request now.")
    match = next((m for m in recycler_matches(db, user, request_id) if m.organization_id == org_id), None)
    if match is None or not match.eligible:
        raise _err(422, "recycler_not_eligible", "That recycler can't take this request. Choose one marked as a good match.")
    r.recycler_organization_id = org_id
    r.status, r.status_note, r.matched_at = EwasteStatus.MATCHED.value, None, utcnow()
    notify(db, [org_owner(db, org_id)], "ewaste.matched", "New e-waste collection request",
           f"{sum(it.quantity for it in r.items)} item(s) in {r.city}. Accept or decline it.", f"/ewaste/requests/{r.id}")
    audit.record(db, "ewaste.matched", actor_id=user.id, entity_type=ENTITY, entity_id=r.id,
                 details={"recycler": match.name}, ip=client.ip)
    db.commit()
    return r


def cancel(db: Session, user: User, request_id: uuid.UUID, reason: str | None, client: Client) -> EwasteRequest:
    r = _owned(db, user, request_id, lock=True)
    if _status(r) not in CANCELLABLE:
        raise _err(409, "invalid_transition", "This request can't be cancelled after pickup.")
    r.status, r.status_note = EwasteStatus.CANCELLED.value, reason or "Cancelled by the requester."
    notify(db, [org_owner(db, r.recycler_organization_id)], "ewaste.cancelled", "A collection request was cancelled",
           reason, f"/ewaste/requests/{r.id}")
    audit.record(db, "ewaste.cancelled", actor_id=user.id, entity_type=ENTITY, entity_id=r.id,
                 details={"reason": reason}, ip=client.ip)
    db.commit()
    return r


# --- Recycler --------------------------------------------------------------------------------
def verified_recycler(user: User) -> Organization:
    org = next((o for o in user.organizations if o.kind == OrganizationKind.RECYCLER.value), None)
    if Role.RECYCLER not in user.role_set or org is None:
        raise _err(403, "forbidden", "Only recyclers can do this.")
    if org.verification_status != VerificationStatus.VERIFIED.value:
        raise _err(403, "recycler_not_verified", "Your recycling organization must be verified by the EcoLoop team first.")
    return org


def _assigned(db: Session, user: User, request_id: uuid.UUID) -> tuple[EwasteRequest, Organization]:
    org = verified_recycler(user)
    r = _get(db, request_id, lock=True)
    if r.recycler_organization_id != org.id:
        raise _not_found()
    return r, org


def recycler_accept(db: Session, user: User, request_id: uuid.UUID, client: Client) -> EwasteRequest:
    r, _ = _assigned(db, user, request_id)
    if _status(r) != EwasteStatus.MATCHED:
        raise _err(409, "invalid_transition", "Only new requests can be accepted.")
    r.status, r.accepted_at = EwasteStatus.ACCEPTED.value, utcnow()
    notify(db, [r.citizen_user_id], "ewaste.accepted", "A recycler accepted your collection request",
           "They'll schedule the pickup next.", f"/ewaste/requests/{r.id}")
    audit.record(db, "ewaste.accepted", actor_id=user.id, entity_type=ENTITY, entity_id=r.id, ip=client.ip)
    db.commit()
    return r


def recycler_reject(db: Session, user: User, request_id: uuid.UUID, reason: str | None, client: Client) -> EwasteRequest:
    r, org = _assigned(db, user, request_id)
    if _status(r) != EwasteStatus.MATCHED:
        raise _err(409, "invalid_transition", "Only new requests can be declined.")
    r.status = EwasteStatus.REJECTED.value
    r.status_note = f"{org.name} couldn't take this request" + (f": {reason}" if reason else ".") + " Choose another recycler."
    r.recycler_organization_id = None
    notify(db, [r.citizen_user_id], "ewaste.rejected", "Please choose another recycler", r.status_note, f"/ewaste/requests/{r.id}")
    audit.record(db, "ewaste.rejected", actor_id=user.id, entity_type=ENTITY, entity_id=r.id,
                 details={"reason": reason}, ip=client.ip)
    db.commit()
    return r


def schedule_pickup(db: Session, user: User, request_id: uuid.UUID, body: SchedulePickup, client: Client) -> EwasteRequest:
    r, _ = _assigned(db, user, request_id)
    if _status(r) not in {EwasteStatus.ACCEPTED, EwasteStatus.PICKUP_SCHEDULED}:
        raise _err(409, "invalid_transition", "A pickup can only be scheduled for accepted requests.")
    if as_utc(body.scheduled_for) < utcnow() - timedelta(hours=1):
        raise _err(422, "invalid_time", "Choose a pickup time in the future.")
    pickup = r.pickup or EwastePickup(request_id=r.id, scheduled_for=body.scheduled_for)
    pickup.scheduled_for = body.scheduled_for
    pickup.collector_name, pickup.collector_phone, pickup.notes = body.collector_name, body.collector_phone, body.notes
    r.pickup = pickup
    rescheduled = _status(r) == EwasteStatus.PICKUP_SCHEDULED
    r.status = EwasteStatus.PICKUP_SCHEDULED.value
    notify(db, [r.citizen_user_id], "ewaste.pickup_scheduled", "Pickup rescheduled" if rescheduled else "Pickup scheduled",
           f"Pickup on {as_utc(body.scheduled_for).strftime('%d %b %Y %H:%M UTC')}" + (f" by {body.collector_name}" if body.collector_name else "") + ".",
           f"/ewaste/requests/{r.id}")
    audit.record(db, "ewaste.pickup_rescheduled" if rescheduled else "ewaste.pickup_scheduled", actor_id=user.id,
                 entity_type=ENTITY, entity_id=r.id, ip=client.ip)
    db.commit()
    return r


def record_receipt(db: Session, user: User, request_id: uuid.UUID, body: RecordReceipt, client: Client) -> EwasteRequest:
    r, _ = _assigned(db, user, request_id)
    if _status(r) != EwasteStatus.PICKED_UP:
        raise _err(409, "invalid_transition", "Items can only be received after pickup.")
    r.status = EwasteStatus.RECEIVED_BY_RECYCLER.value
    r.received_weight_kg, r.received_notes = body.received_weight_kg, body.notes
    notify(db, [r.citizen_user_id], "ewaste.received", "The recycler received your items", None, f"/ewaste/requests/{r.id}")
    audit.record(db, "ewaste.received", actor_id=user.id, entity_type=ENTITY, entity_id=r.id,
                 details={"weight_kg": body.received_weight_kg}, ip=client.ip)
    db.commit()
    return r


def recycler_step(db: Session, user: User, request_id: uuid.UUID, step: str, client: Client) -> EwasteRequest:
    if step not in RECYCLER_STEPS:
        raise _not_found()
    expected, target = RECYCLER_STEPS[step]
    r, org = _assigned(db, user, request_id)
    if _status(r) != expected:
        raise _err(409, "invalid_transition", "That step isn't possible for this request right now.")
    r.status = target.value
    now = utcnow()
    if target == EwasteStatus.PICKED_UP and r.pickup is not None:
        r.pickup.picked_up_at = now
    if target == EwasteStatus.COMPLETED:
        r.completed_at = now
        db.add(ImpactRecord(module="ewaste", source_id=r.id, donor_user_id=r.citizen_user_id, organization_id=org.id,
                            category_slug=None, quantity=sum(it.quantity for it in r.items), unit="items",
                            estimated_meals=None, weight_kg=r.received_weight_kg, completed_at=now))
    titles = {EwasteStatus.PICKED_UP: "Your items were picked up", EwasteStatus.PROCESSING: "Your items are being processed",
              EwasteStatus.RECYCLED: "Your items were recycled", EwasteStatus.COMPLETED: "Your e-waste collection is complete"}
    notify(db, [r.citizen_user_id], f"ewaste.{target.value}", titles[target],
           "Thank you for recycling responsibly." if target == EwasteStatus.COMPLETED else None,
           f"/ewaste/requests/{r.id}")
    if target == EwasteStatus.COMPLETED:
        notify(db, [r.citizen_user_id], "review.request", f"Rate {org.name}",
               "How was the collection? Your rating helps others choose a recycler.", f"/ewaste/requests/{r.id}#reviews")
        notify(db, [org.owner_user_id], "review.request", "Rate the requester of a completed collection",
               "Your rating helps other recyclers know what to expect.", f"/ewaste/requests/{r.id}#reviews")
    audit.record(db, f"ewaste.{target.value}", actor_id=user.id, entity_type=ENTITY, entity_id=r.id, ip=client.ip)
    db.commit()
    return r


# --- Reading -----------------------------------------------------------------------------------
def viewer_role(user: User, r: EwasteRequest) -> str | None:
    if r.citizen_user_id == user.id:
        return "citizen"
    org_ids = {o.id for o in user.organizations if o.kind == OrganizationKind.RECYCLER.value
               and o.verification_status == VerificationStatus.VERIFIED.value}
    if r.recycler_organization_id in org_ids:
        return "recycler"
    if Role.ADMIN in user.role_set:
        return "admin"
    return None


def get_visible(db: Session, user: User, request_id: uuid.UUID) -> tuple[EwasteRequest, str]:
    r = _get(db, request_id)
    role = viewer_role(user, r)
    if role is None:
        raise _not_found()
    return r, role


def _party(db: Session, user_id: uuid.UUID | None) -> Party | None:
    u = load_user(db, user_id) if user_id else None
    if u is None:
        return None
    return Party(name=u.profile.full_name if u.profile else "", phone=u.profile.phone if u.profile else None, email=u.email)


def _timeline(db: Session, r: EwasteRequest) -> list[TimelineEvent]:
    rows = db.scalars(select(AuditLog).where(AuditLog.entity_type == ENTITY, AuditLog.entity_id == str(r.id))
                      .order_by(AuditLog.created_at)).all()
    from app.services.history import actor_names

    org = db.get(Organization, r.recycler_organization_id) if r.recycler_organization_id else None
    names = actor_names(db, {row.actor_user_id for row in rows}, [org])
    return [TimelineEvent(action=row.action.removeprefix("ewaste."), at=row.created_at,
                          note=(row.details or {}).get("reason") if row.details else None,
                          by=names.get(row.actor_user_id) if row.actor_user_id else None) for row in rows]


def to_out(db: Session, r: EwasteRequest, role: str, distance_from: tuple[float, float] | None = None,
           with_timeline: bool = True) -> EwasteRequestOut:
    labels = category_labels(db, active_only=False)
    full_address = role in {"citizen", "admin"} or (role == "recycler" and _status(r) not in {EwasteStatus.MATCHED})
    org = db.get(Organization, r.recycler_organization_id) if r.recycler_organization_id else None
    recycler = None
    if org is not None:
        owner = _party(db, org.owner_user_id)
        recycler = Party(name=org.name, phone=org.contact_phone or (owner.phone if owner else None),
                         email=org.contact_email or (owner.email if owner else None))
    items = []
    for it in r.items:
        photo = db.get(StoredFile, it.photo_file_id) if it.photo_file_id else None
        items.append(ItemOut(
            id=it.id, photo_url=uploads.view_url(photo), ai_predicted_category=it.ai_predicted_category,
            ai_predicted_label=labels.get(it.ai_predicted_category) if it.ai_predicted_category else None,
            ai_confidence=it.ai_confidence, confirmed_category=it.confirmed_category,
            confirmed_label=labels.get(it.confirmed_category, it.confirmed_category),
            ai_agreed=(it.ai_predicted_category == it.confirmed_category) if it.ai_predicted_category else None,
            description=it.description, quantity=it.quantity, approx_weight_kg=it.approx_weight_kg, condition=it.condition,  # type: ignore[arg-type]
        ))
    return EwasteRequestOut(
        id=r.id, status=_status(r), status_note=r.status_note, viewer_role=role, items=items,
        total_items=sum(it.quantity for it in r.items), estimated_weight_kg=_estimated_weight(r),
        location=LocationOut(**{f: getattr(r, f) for f in LOCATION_FIELDS}) if full_address else None,
        approx_latitude=approximate(r.latitude), approx_longitude=approximate(r.longitude), city=r.city,
        distance_km=round(haversine_km(distance_from[0], distance_from[1], r.latitude, r.longitude), 1) if distance_from else None,
        preferred_from=r.preferred_from, preferred_to=r.preferred_to, notes=r.notes,
        recycler=recycler if role != "recycler" else None, recycler_id=r.recycler_organization_id,
        citizen=_party(db, r.citizen_user_id) if role == "admin" or (role == "recycler" and full_address) else None,
        pickup=EwastePickupOut(scheduled_for=r.pickup.scheduled_for, collector_name=r.pickup.collector_name,
                               collector_phone=r.pickup.collector_phone, picked_up_at=r.pickup.picked_up_at,
                               notes=r.pickup.notes) if r.pickup else None,
        received_weight_kg=r.received_weight_kg, received_notes=r.received_notes, created_at=r.created_at,
        completed_at=r.completed_at, timeline=_timeline(db, r) if with_timeline else None,
        recycler_rating=_rating(db, org_id=r.recycler_organization_id) if r.recycler_organization_id else None,
        citizen_id=r.citizen_user_id if role in {"recycler", "admin"} else None,
        citizen_rating=_rating(db, user_id=r.citizen_user_id) if role in {"recycler", "admin"} else None,
    )


def _rating(db: Session, user_id: uuid.UUID | None = None, org_id: uuid.UUID | None = None) -> RatingBrief:
    from app.services import reviews

    b = reviews.brief_for_user(db, user_id, context="ewaste") if user_id else reviews.brief_for_org(db, org_id)  # type: ignore[arg-type]
    return RatingBrief(average=b.average, count=b.count)


def my_requests(db: Session, user: User) -> list[EwasteRequest]:
    return list(db.scalars(select(EwasteRequest).where(EwasteRequest.citizen_user_id == user.id)
                           .options(selectinload(EwasteRequest.items), selectinload(EwasteRequest.pickup))
                           .order_by(EwasteRequest.created_at.desc()).limit(200)).all())


def recycler_requests(db: Session, user: User) -> tuple[list[EwasteRequest], Organization]:
    org = verified_recycler(user)
    rows = db.scalars(select(EwasteRequest).where(EwasteRequest.recycler_organization_id == org.id)
                      .options(selectinload(EwasteRequest.items), selectinload(EwasteRequest.pickup))
                      .order_by(EwasteRequest.created_at.desc()).limit(300)).all()
    return list(rows), org


# --- Analytics -----------------------------------------------------------------------------------
WEIGHT_NOTE = "Sum of weights recorded by recyclers on receipt; collections without a recorded weight aren't counted."


def summary(db: Session, citizen_id: uuid.UUID | None = None) -> EwasteSummary:
    stmt = select(ImpactRecord).where(ImpactRecord.module == "ewaste")
    if citizen_id:
        stmt = stmt.where(ImpactRecord.donor_user_id == citizen_id)
    records = db.scalars(stmt).all()
    completed_ids = [r.source_id for r in records]
    by_cat: dict[str, int] = {}
    if completed_ids:
        for cat, qty in db.execute(select(EwasteItem.confirmed_category, func.sum(EwasteItem.quantity))
                                   .where(EwasteItem.request_id.in_(completed_ids)).group_by(EwasteItem.confirmed_category)).all():
            by_cat[cat] = int(qty or 0)
    open_stmt: Any = select(func.count()).select_from(EwasteRequest).where(EwasteRequest.status.notin_(
        [EwasteStatus.COMPLETED.value, EwasteStatus.CANCELLED.value]))
    if citizen_id:
        open_stmt = open_stmt.where(EwasteRequest.citizen_user_id == citizen_id)
    recyclers = db.scalar(select(func.count(func.distinct(ImpactRecord.organization_id))).where(ImpactRecord.module == "ewaste")) or 0
    return EwasteSummary(
        completed_collections=len(records), items_collected=int(sum(r.quantity for r in records)),
        recycled_weight_kg=round(sum(r.weight_kg or 0 for r in records), 2), recycled_weight_note=WEIGHT_NOTE,
        items_by_category=by_cat, active_recyclers=int(recyclers), open_requests=int(db.scalar(open_stmt) or 0),
    )
