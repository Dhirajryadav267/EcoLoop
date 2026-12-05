"""Onboarding, organization profiles and partner verification."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_password, utcnow
from app.models.catalog import DonorType, OrganizationKind, VerificationStatus
from app.models.enums import Role
from app.models.identity import Profile, User, UserRole
from app.models.organization import Organization, VolunteerProfile
from app.schemas.onboarding import (
    LocationIn,
    OnboardingRequest,
    OrganizationBase,
    OrganizationUpdate,
    VerificationDecision,
    VolunteerDetails,
)
from app.services import audit
from app.services.notifications import admin_ids, notify
from app.services.serializers import LOCATION_FIELDS
from app.services.auth import Client, load_user
from app.services.passwords import password_problem

# Changing these on a verified organization requires re-verification.
IDENTITY_FIELDS = {"name", "registration_number"}


def _apply_location(target: object, location: LocationIn) -> None:
    for field in LOCATION_FIELDS:
        setattr(target, field, getattr(location, field))


def _new_org(kind: OrganizationKind, details: OrganizationBase, fallback: LocationIn, **extra: object) -> Organization:
    org = Organization(
        kind=kind.value,
        name=details.name,
        registration_number=details.registration_number,
        description=details.description,
        contact_phone=details.contact_phone,
        contact_email=details.contact_email,
        website=details.website,
        verification_status=VerificationStatus.PENDING.value,
        **extra,
    )
    _apply_location(org, details.location or fallback)
    return org


def complete_onboarding(db: Session, user: User, body: OnboardingRequest, client: Client) -> User:
    if user.onboarding_completed:
        raise AppError(409, "already_onboarded", "Your account is already set up.")

    if body.password:
        if user.password_hash:
            raise AppError(400, "password_exists", "Your account already has a password; change it from Account.")
        problem = password_problem(body.password, user.email)
        if problem:
            raise AppError(422, "weak_password", problem)
        user.password_hash = hash_password(body.password)

    profile = user.profile or Profile(full_name="")
    if user.profile is None:
        user.profile = profile
    profile.full_name = body.full_name
    profile.phone = body.phone
    _apply_location(profile, body.location)

    if body.ngo:
        user.organizations.append(_new_org(
            OrganizationKind.NGO, body.ngo, body.location,
            service_radius_km=body.ngo.service_radius_km,
            daily_meal_capacity=body.ngo.daily_meal_capacity,
            accepted_food_categories=[c.value for c in body.ngo.accepted_food_categories],
        ))
    if body.recycler:
        user.organizations.append(_new_org(
            OrganizationKind.RECYCLER, body.recycler, body.location,
            service_radius_km=body.recycler.service_radius_km,
            monthly_capacity_kg=body.recycler.monthly_capacity_kg,
            accepted_ewaste_categories=[c.value for c in body.recycler.accepted_ewaste_categories],
        ))
    if body.food_donor and body.food_donor.business:
        user.organizations.append(_new_org(
            OrganizationKind.FOOD_BUSINESS, body.food_donor.business, body.location,
            business_type=body.food_donor.donor_type.value,
        ))
    if body.volunteer:
        _set_volunteer(user, body.volunteer)

    for role in body.roles:
        if role not in user.role_set:
            user.roles.append(UserRole(role=role.value))
    user.onboarding_completed = True
    for org in user.organizations:
        if org.verification_status == VerificationStatus.PENDING.value:
            kind = {"ngo": "NGO", "recycler": "recycler", "food_business": "food business"}[org.kind]
            notify(db, admin_ids(db), "admin.verification_needed", f"New {kind} to verify: {org.name}",
                   f"{org.city}. Registration: {org.registration_number or 'not given'}.", "/admin/verifications")
    audit.record(db, "auth.onboarding_completed", actor_id=user.id, entity_type="user", entity_id=user.id,
                 details={"roles": [r.value for r in body.roles], "password_set": bool(body.password)},
                 ip=client.ip)
    db.commit()
    return load_user(db, user.id)  # type: ignore[return-value]


def _set_volunteer(user: User, details: VolunteerDetails) -> None:
    v = user.volunteer_profile or VolunteerProfile(user_id=user.id)
    v.vehicle_type = details.vehicle_type.value
    v.availability_days = [d.value for d in details.availability_days]
    v.service_radius_km = details.service_radius_km
    user.volunteer_profile = v


def update_volunteer(db: Session, user: User, details: VolunteerDetails, client: Client) -> User:
    if Role.VOLUNTEER not in user.role_set:
        raise AppError(403, "forbidden", "Only volunteers have volunteer details.")
    _set_volunteer(user, details)
    audit.record(db, "volunteer.updated", actor_id=user.id, entity_type="user", entity_id=user.id, ip=client.ip)
    db.commit()
    return load_user(db, user.id)  # type: ignore[return-value]


def get_owned_organization(db: Session, user: User, org_id: uuid.UUID) -> Organization:
    org = db.scalar(select(Organization).where(Organization.id == org_id, Organization.owner_user_id == user.id))
    if org is None:  # 404 rather than 403: don't reveal other users' organizations
        raise AppError(404, "not_found", "Organization not found.")
    return org


def update_organization(db: Session, user: User, org_id: uuid.UUID, body: OrganizationUpdate, client: Client) -> Organization:
    org = get_owned_organization(db, user, org_id)
    changes = body.model_dump(exclude_unset=True)
    kind = OrganizationKind(org.kind)

    # Fields that only make sense for one kind of organization.
    allowed_extra = {
        OrganizationKind.NGO: {"service_radius_km", "daily_meal_capacity", "accepted_food_categories"},
        OrganizationKind.RECYCLER: {"service_radius_km", "monthly_capacity_kg", "accepted_ewaste_categories"},
        OrganizationKind.FOOD_BUSINESS: {"business_type"},
    }[kind]
    kind_specific = {"service_radius_km", "daily_meal_capacity", "monthly_capacity_kg",
                     "accepted_food_categories", "accepted_ewaste_categories", "business_type"}
    invalid = (set(changes) & kind_specific) - allowed_extra
    if invalid:
        raise AppError(422, "invalid_field", f"These fields don't apply to this organization: {', '.join(sorted(invalid))}.")
    if body.business_type == DonorType.INDIVIDUAL:
        raise AppError(422, "invalid_field", "A business can't have the type 'individual'.")
    for required in ("name", "registration_number") if kind != OrganizationKind.FOOD_BUSINESS else ("name",):
        if required in changes and not changes[required]:
            raise AppError(422, "invalid_field", f"{required.replace('_', ' ').capitalize()} can't be empty.")

    identity_changed = any(f in changes and changes[f] != getattr(org, f) for f in IDENTITY_FIELDS)
    location = changes.pop("location", None)
    if location is not None:
        _apply_location(org, body.location)  # type: ignore[arg-type]
    for field, value in changes.items():
        if isinstance(value, list):
            value = [getattr(v, "value", v) for v in value]
        elif hasattr(value, "value"):
            value = value.value
        setattr(org, field, value)

    if identity_changed and org.verification_status != VerificationStatus.PENDING.value:
        org.verification_status = VerificationStatus.PENDING.value
        org.verified_at = None
        org.verified_by_id = None
        org.verification_note = "Details changed; awaiting re-verification."
        notify(db, admin_ids(db), "admin.verification_needed", f"{org.name} changed its details",
               "Its name or registration number changed, so it needs re-verifying.", "/admin/verifications")
    audit.record(db, "organization.updated", actor_id=user.id, entity_type="organization", entity_id=org.id,
                 details={"fields": sorted(body.model_dump(exclude_unset=True)), "reverify": identity_changed},
                 ip=client.ip)
    db.commit()
    return org


def decide_verification(db: Session, admin: User, org_id: uuid.UUID, body: VerificationDecision, client: Client) -> Organization:
    org = db.get(Organization, org_id)
    if org is None:
        raise AppError(404, "not_found", "Organization not found.")
    org.verification_status = body.decision.value
    org.verification_note = body.note
    org.verified_at = utcnow() if body.decision == VerificationStatus.VERIFIED else None
    org.verified_by_id = admin.id
    verified = body.decision == VerificationStatus.VERIFIED
    notify(db, [org.owner_user_id], f"organization.{body.decision.value}",
           f"{org.name} is verified" if verified else f"{org.name} wasn't approved",
           "Partner features are now available." if verified else body.note, "/dashboard")
    audit.record(db, f"organization.{body.decision.value}", actor_id=admin.id, entity_type="organization",
                 entity_id=org.id, details={"note": body.note}, ip=client.ip)
    db.commit()
    return org
