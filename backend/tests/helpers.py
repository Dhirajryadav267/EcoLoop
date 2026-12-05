from __future__ import annotations

from typing import Any

LOCATION = {
    "address_line": "12 MG Road, Camp",
    "city": "Pune",
    "region": "Maharashtra",
    "postal_code": "411001",
    "country": "IN",
    "latitude": 18.5167,
    "longitude": 73.8776,
}

NGO = {
    "name": "Annapurna Food Bank",
    "registration_number": "MH/2019/0042",
    "contact_phone": "+91 20 5555 0101",
    "service_radius_km": 12,
    "daily_meal_capacity": 300,
    "accepted_food_categories": ["cooked_meals", "bakery"],
}

RECYCLER = {
    "name": "GreenCircuit Recyclers",
    "registration_number": "SPCB/EW/2021/118",
    "service_radius_km": 40,
    "monthly_capacity_kg": 5000,
    "accepted_ewaste_categories": ["laptops", "mobile_phones", "batteries"],
}

VOLUNTEER = {"vehicle_type": "two_wheeler", "availability_days": ["sat", "sun"], "service_radius_km": 8}


def onboarding_payload(roles: list[str], **extra: Any) -> dict[str, Any]:
    """A complete, valid onboarding body for the given roles."""
    body: dict[str, Any] = {
        "full_name": "Asha Rao",
        "phone": "+91 98765 43210",
        "location": LOCATION,
        "roles": roles,
    }
    if "food_donor" in roles:
        body["food_donor"] = {"donor_type": "restaurant", "business": {"name": "Spice Route Kitchen"}}
    if "ngo" in roles:
        body["ngo"] = NGO
    if "recycler" in roles:
        body["recycler"] = RECYCLER
    if "volunteer" in roles:
        body["volunteer"] = VOLUNTEER
    body.update(extra)
    return body

FAR_LOCATION = {**LOCATION, "city": "Delhi", "latitude": 28.6139, "longitude": 77.2090}
