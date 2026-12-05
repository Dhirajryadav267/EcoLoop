from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.models.identity import User
from app.services import auth as auth_service
from app.services import geocoding
from app.services.auth import Client
from tests.helpers import LOCATION, NGO, RECYCLER, VOLUNTEER, onboarding_payload

PASSWORD = "green-planet-42"


def signup(client: TestClient, email: str = "asha@example.org") -> dict[str, str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Asha"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def onboard(client: TestClient, roles: list[str], email: str = "asha@example.org", **extra: Any):  # type: ignore[no-untyped-def]
    headers = signup(client, email)
    return headers, client.post("/api/v1/auth/onboarding", json=onboarding_payload(roles, **extra), headers=headers)


def test_full_onboarding_saves_profile_and_organizations(client: TestClient) -> None:
    _, res = onboard(client, ["citizen", "ngo", "recycler", "volunteer", "food_donor"])
    assert res.status_code == 200, res.text
    me = res.json()
    assert me["onboarding_completed"] is True
    assert me["roles"] == ["citizen", "food_donor", "ngo", "recycler", "volunteer"]
    assert me["profile"]["phone"] == "+91 98765 43210"
    assert me["profile"]["city"] == "Pune" and me["profile"]["latitude"] == LOCATION["latitude"]

    orgs = {o["kind"]: o for o in me["organizations"]}
    assert set(orgs) == {"ngo", "recycler", "food_business"}
    assert all(o["verification_status"] == "pending" for o in orgs.values())
    assert orgs["ngo"]["daily_meal_capacity"] == 300
    assert orgs["ngo"]["accepted_food_categories"] == ["cooked_meals", "bakery"]
    assert orgs["recycler"]["accepted_ewaste_categories"] == ["laptops", "mobile_phones", "batteries"]
    assert orgs["food_business"]["business_type"] == "restaurant"
    # Organization location defaults to the person's location.
    assert orgs["ngo"]["location"]["city"] == "Pune"
    assert me["volunteer"] == VOLUNTEER | {"service_radius_km": 8.0}


def test_individual_food_donor_needs_no_business(client: TestClient) -> None:
    _, res = onboard(client, ["food_donor"], food_donor={"donor_type": "individual"})
    assert res.status_code == 200
    assert res.json()["organizations"] == []


@pytest.mark.parametrize(
    ("roles", "drop", "message"),
    [
        (["ngo"], "ngo", "Enter your NGO details."),
        (["recycler"], "recycler", "Enter your recycler details."),
        (["volunteer"], "volunteer", "Enter your volunteer details."),
    ],
)
def test_each_role_requires_its_details(client: TestClient, roles: list[str], drop: str, message: str) -> None:
    headers = signup(client)
    body = onboarding_payload(roles)
    del body[drop]
    res = client.post("/api/v1/auth/onboarding", json=body, headers=headers)
    assert res.status_code == 422
    assert message in str(res.json()["error"]["fields"])


def test_business_donor_requires_business_details(client: TestClient) -> None:
    _, res = onboard(client, ["food_donor"], food_donor={"donor_type": "hotel"})
    assert res.status_code == 422


def test_ngo_needs_registration_number_and_categories(client: TestClient) -> None:
    _, res = onboard(client, ["ngo"], ngo=NGO | {"registration_number": "  ", "accepted_food_categories": []})
    assert res.status_code == 422


def test_location_requires_coordinates(client: TestClient) -> None:
    location = {k: v for k, v in LOCATION.items() if k != "latitude"}
    _, res = onboard(client, ["citizen"], location=location)
    assert res.status_code == 422


def test_google_user_can_set_password_during_onboarding(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    user = User(email="g@example.org", email_verified=True)
    db.add(user)
    db.commit()
    token = auth_service.issue_session(db, user, Client(None, None)).access_token
    headers = {"Authorization": f"Bearer {token}"}

    res = client.post("/api/v1/auth/onboarding", headers=headers,
                      json=onboarding_payload(["citizen"], password="my-new-password-1"))
    assert res.status_code == 200 and res.json()["has_password"] is True
    login = client.post("/api/v1/auth/login", json={"email": "g@example.org", "password": "my-new-password-1"})
    assert login.status_code == 200


def test_onboarding_password_rejected_when_one_exists(client: TestClient) -> None:
    _, res = onboard(client, ["citizen"], password="another-password-1")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "password_exists"


# --- Organizations after onboarding ---------------------------------------------------
def _org_id(me: dict, kind: str) -> str:
    return next(o["id"] for o in me["organizations"] if o["kind"] == kind)


def test_owner_can_update_organization(client: TestClient) -> None:
    headers, res = onboard(client, ["ngo"])
    org_id = _org_id(res.json(), "ngo")
    upd = client.patch(f"/api/v1/organizations/{org_id}", headers=headers,
                       json={"daily_meal_capacity": 450, "accepted_food_categories": ["dairy"]})
    assert upd.status_code == 200
    assert upd.json()["daily_meal_capacity"] == 450
    assert upd.json()["accepted_food_categories"] == ["dairy"]


def test_fields_from_other_kinds_are_rejected(client: TestClient) -> None:
    headers, res = onboard(client, ["ngo"])
    org_id = _org_id(res.json(), "ngo")
    upd = client.patch(f"/api/v1/organizations/{org_id}", headers=headers, json={"monthly_capacity_kg": 10})
    assert upd.status_code == 422


def test_other_users_cannot_update_organization(client: TestClient) -> None:
    _, res = onboard(client, ["ngo"])
    org_id = _org_id(res.json(), "ngo")
    other, _ = onboard(client, ["citizen"], email="other@example.org")
    upd = client.patch(f"/api/v1/organizations/{org_id}", headers=other, json={"name": "Hijacked"})
    assert upd.status_code == 404


def _admin_headers(client: TestClient, db) -> dict[str, str]:  # type: ignore[no-untyped-def]
    client.post("/api/v1/auth/register", json={"email": "root@example.org", "password": PASSWORD, "full_name": "Root"})
    auth_service.ensure_admin(db, "root@example.org", None)
    login = client.post("/api/v1/auth/login", json={"email": "root@example.org", "password": PASSWORD})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_admin_verification_flow(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    owner, res = onboard(client, ["ngo", "recycler"])
    ngo_id, rec_id = _org_id(res.json(), "ngo"), _org_id(res.json(), "recycler")

    assert client.get("/api/v1/admin/organizations", headers=owner).status_code == 403
    admin = _admin_headers(client, db)
    pending = client.get("/api/v1/admin/organizations", headers=admin).json()
    assert pending["total"] == 2
    assert pending["items"][0]["owner_email"] == "asha@example.org"

    ok = client.post(f"/api/v1/admin/organizations/{ngo_id}/decision", headers=admin, json={"decision": "verified"})
    assert ok.json()["verification_status"] == "verified"
    no_reason = client.post(f"/api/v1/admin/organizations/{rec_id}/decision", headers=admin, json={"decision": "rejected"})
    assert no_reason.status_code == 422
    rejected = client.post(f"/api/v1/admin/organizations/{rec_id}/decision", headers=admin,
                           json={"decision": "rejected", "note": "Licence number not found in SPCB register."})
    assert rejected.json()["verification_note"].startswith("Licence")

    # Renaming a verified organization sends it back for verification.
    renamed = client.patch(f"/api/v1/organizations/{ngo_id}", headers=owner, json={"name": "Annapurna Trust"})
    assert renamed.json()["verification_status"] == "pending"


def test_volunteer_details_can_be_updated(client: TestClient) -> None:
    headers, _ = onboard(client, ["volunteer"])
    res = client.put("/api/v1/profiles/me/volunteer", headers=headers,
                     json={"vehicle_type": "car", "availability_days": ["mon"], "service_radius_km": 20})
    assert res.status_code == 200 and res.json()["volunteer"]["vehicle_type"] == "car"


def test_non_volunteer_cannot_set_volunteer_details(client: TestClient) -> None:
    headers, _ = onboard(client, ["citizen"])
    res = client.put("/api/v1/profiles/me/volunteer", headers=headers, json=VOLUNTEER)
    assert res.status_code == 403


def test_meta_options_lists_categories(client: TestClient) -> None:
    body = client.get("/api/v1/meta/options").json()
    assert {"value": "tablets", "label": "Tablets"} in body["ewaste_categories"]
    assert {o["value"] for o in body["food_categories"]} >= {"cooked_meals", "bakery"}


# --- Geocoding -------------------------------------------------------------------------
def test_geocoding_unavailable_without_user_agent(client: TestClient) -> None:
    headers = signup(client)
    res = client.get("/api/v1/geo/search?q=MG Road Pune", headers=headers)
    assert res.status_code == 503 and res.json()["error"]["code"] == "geocoding_unavailable"


def test_geocoding_requires_sign_in(client: TestClient) -> None:
    assert client.get("/api/v1/geo/search?q=MG Road Pune").status_code == 401


def test_geocoding_parses_and_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NOMINATIM_USER_AGENT", "EcoLoop-tests/1.0 (tests@example.org)")
    get_settings.cache_clear()
    calls: list[dict] = []

    def fake_get(url: str, params: dict, headers: dict, timeout: float) -> httpx.Response:
        calls.append({"url": url, "params": params, "headers": headers})
        payload = [{"lat": "18.5167", "lon": "73.8776", "display_name": "MG Road, Camp, Pune, Maharashtra, 411001, India",
                    "address": {"road": "MG Road", "suburb": "Camp", "city": "Pune", "state": "Maharashtra",
                                "postcode": "411001", "country_code": "in"}}]
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr(geocoding.httpx, "get", fake_get)
    try:
        with TestClient(create_app(get_settings())) as c:
            headers = signup(c)
            first = c.get("/api/v1/geo/search?q=MG Road  Pune&country=in", headers=headers)
            assert first.status_code == 200
            assert first.json()[0] | {} == {
                "display_name": "MG Road, Camp, Pune, Maharashtra, 411001, India",
                "latitude": 18.5167, "longitude": 73.8776, "address_line": "MG Road, Camp",
                "city": "Pune", "region": "Maharashtra", "postal_code": "411001", "country": "IN",
            }
            assert calls[0]["headers"]["User-Agent"].startswith("EcoLoop-tests")
            assert calls[0]["params"]["countrycodes"] == "in"
            # Same query (different spacing/case) is served from the cache.
            again = c.get("/api/v1/geo/search?q=mg road pune&country=IN", headers=headers)
            assert again.status_code == 200 and len(calls) == 1
    finally:
        get_settings.cache_clear()


# --- Adding roles later -------------------------------------------------------------------
def test_add_role_with_details_after_onboarding(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    from app.services import auth as auth_service

    headers, _ = onboard(client, ["citizen"])
    res = client.post("/api/v1/auth/roles", headers=headers, json={"roles": ["volunteer", "ngo"], "volunteer": VOLUNTEER, "ngo": NGO})
    assert res.status_code == 200, res.text
    me = res.json()
    assert me["roles"] == ["citizen", "ngo", "volunteer"]
    org = next(o for o in me["organizations"] if o["kind"] == "ngo")
    assert org["verification_status"] == "pending" and org["location"]["city"] == "Pune"  # defaults to profile location
    assert me["volunteer"]["vehicle_type"] == "two_wheeler"


def test_add_role_requires_its_details(client: TestClient) -> None:
    headers, _ = onboard(client, ["citizen"])
    res = client.post("/api/v1/auth/roles", headers=headers, json={"roles": ["recycler"]})
    assert res.status_code == 422 and res.json()["error"]["code"] == "details_required"


def test_cannot_self_add_admin_or_existing_role(client: TestClient) -> None:
    headers, _ = onboard(client, ["citizen"])
    assert client.post("/api/v1/auth/roles", headers=headers, json={"roles": ["admin"]}).status_code == 422
    assert client.post("/api/v1/auth/roles", headers=headers, json={"roles": ["citizen"]}).json()["error"]["code"] == "already_has_roles"


def test_readding_a_removed_partner_role_reuses_its_organization(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    from sqlalchemy import delete

    from app.models.identity import UserRole

    headers, res = onboard(client, ["ngo"])
    db.execute(delete(UserRole).where(UserRole.role == "ngo"))
    db.commit()
    again = client.post("/api/v1/auth/roles", headers=headers, json={"roles": ["ngo"]})
    assert again.status_code == 200 and len(again.json()["organizations"]) == 1
