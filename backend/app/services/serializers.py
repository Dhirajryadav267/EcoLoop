"""Convert ORM rows into API response models (never return ORM objects)."""

from __future__ import annotations

from app.models.catalog import DonorType, OrganizationKind, VerificationStatus
from app.models.organization import Organization, VolunteerProfile
from app.schemas.onboarding import LocationOut, OrganizationOut, VolunteerOut

LOCATION_FIELDS = ("address_line", "city", "region", "postal_code", "country", "latitude", "longitude")


def organization_out(org: Organization) -> OrganizationOut:
    return OrganizationOut(
        id=org.id,
        kind=OrganizationKind(org.kind),
        name=org.name,
        business_type=DonorType(org.business_type) if org.business_type else None,
        registration_number=org.registration_number,
        description=org.description,
        contact_phone=org.contact_phone,
        contact_email=org.contact_email,
        website=org.website,
        location=LocationOut(**{f: getattr(org, f) for f in LOCATION_FIELDS}),
        service_radius_km=org.service_radius_km,
        daily_meal_capacity=org.daily_meal_capacity,
        monthly_capacity_kg=org.monthly_capacity_kg,
        accepted_food_categories=org.accepted_food_categories,  # type: ignore[arg-type]
        accepted_ewaste_categories=org.accepted_ewaste_categories,  # type: ignore[arg-type]
        verification_status=VerificationStatus(org.verification_status),
        verification_note=org.verification_note,
        created_at=org.created_at,
    )


def volunteer_out(v: VolunteerProfile | None) -> VolunteerOut | None:
    if v is None:
        return None
    return VolunteerOut(vehicle_type=v.vehicle_type, availability_days=v.availability_days,  # type: ignore[arg-type]
                        service_radius_km=v.service_radius_km)
