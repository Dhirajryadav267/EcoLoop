"""Food rescue: listings, uploads, discovery, requests, pickups, matching, analytics."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select, update

from app.models.food import FoodDonation
from app.models.organization import Organization
from app.services import auth as auth_service
from tests.helpers import LOCATION, NGO, VOLUNTEER, onboarding_payload

PASSWORD = "green-planet-42"
FAR_AWAY = {**LOCATION, "city": "Delhi", "latitude": 28.6139, "longitude": 77.2090}


def iso(dt: datetime) -> str:
    return dt.isoformat()


def now() -> datetime:
    return datetime.now(UTC)


def make_user(client: TestClient, email: str, roles: list[str], **extra: Any) -> dict[str, str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": email.split("@")[0]})
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    onboard = client.post("/api/v1/auth/onboarding", json=onboarding_payload(roles, **extra), headers=headers)
    assert onboard.status_code == 200, onboard.text
    return headers


def verify_all_ngos(db) -> None:  # type: ignore[no-untyped-def]
    db.execute(update(Organization).values(verification_status="verified"))
    db.commit()


def donation_body(**overrides: Any) -> dict[str, Any]:
    body = {
        "title": "Veg biryani from lunch buffet",
        "description": "Packed in steel containers.",
        "category": "cooked_meals",
        "diet": "veg",
        "quantity": 40,
        "quantity_unit": "plates",
        "prepared_at": iso(now() - timedelta(hours=1)),
        "storage_method": "hot_holding",
        "pickup_deadline": iso(now() + timedelta(hours=3)),
        "pickup_location": LOCATION,
        "pickup_notes": "Ask for Ravi at the kitchen door.",
        "publish": True,
    }
    body.update(overrides)
    return body


@pytest.fixture
def world(client: TestClient, db):  # type: ignore[no-untyped-def]
    """A donor, two verified NGOs nearby, a far-away NGO and a volunteer."""
    donor = make_user(client, "donor@example.org", ["food_donor"])
    ngo_a = make_user(client, "ngo-a@example.org", ["ngo"])
    ngo_b = make_user(client, "ngo-b@example.org", ["ngo"], ngo={**NGO, "name": "Second Helping"})
    far = make_user(client, "ngo-far@example.org", ["ngo"], location=FAR_AWAY, ngo={**NGO, "name": "Delhi Meals"})
    volunteer = make_user(client, "vol@example.org", ["volunteer"], volunteer={**VOLUNTEER, "availability_days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]})
    verify_all_ngos(db)
    return {"donor": donor, "ngo_a": ngo_a, "ngo_b": ngo_b, "far": far, "volunteer": volunteer}


def create(client: TestClient, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    res = client.post("/api/v1/food/donations", json=donation_body(**overrides), headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


# --- Listing ------------------------------------------------------------------------------
def test_donor_creates_and_publishes(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    draft = create(client, world["donor"], publish=False)
    assert draft["status"] == "draft" and draft["viewer_role"] == "donor"
    assert draft["location"]["city"] == "Pune"  # donor sees the exact address
    published = client.post(f"/api/v1/food/donations/{draft['id']}/publish", headers=world["donor"]).json()
    assert published["status"] == "available" and published["published_at"]
    timeline = [e["action"] for e in published["timeline"]]
    assert timeline == ["created", "published"]


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"pickup_deadline": iso(now() - timedelta(hours=2)), "prepared_at": iso(now() - timedelta(hours=3))}, "deadline_too_soon"),
        ({"prepared_at": iso(now() + timedelta(hours=2))}, "invalid_time"),
        ({"category": "not-a-category"}, "invalid_category"),
    ],
)
def test_invalid_listings_are_rejected(client: TestClient, world, overrides: dict, code: str) -> None:  # type: ignore[no-untyped-def]
    res = client.post("/api/v1/food/donations", json=donation_body(**overrides), headers=world["donor"])
    assert res.status_code == 422
    assert res.json()["error"]["code"] == code


def test_time_order_is_validated(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    body = donation_body(safe_until=iso(now() + timedelta(hours=1)))  # before the pickup deadline
    res = client.post("/api/v1/food/donations", json=body, headers=world["donor"])
    assert res.status_code == 422
    naive = donation_body(pickup_deadline=(now() + timedelta(hours=3)).replace(tzinfo=None).isoformat())
    assert client.post("/api/v1/food/donations", json=naive, headers=world["donor"]).status_code == 422


def test_only_food_donors_can_list(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    res = client.post("/api/v1/food/donations", json=donation_body(), headers=world["ngo_a"])
    assert res.status_code == 403


def test_drafts_are_private_and_other_donors_cannot_edit(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    draft = create(client, world["donor"], publish=False)
    assert client.get(f"/api/v1/food/donations/{draft['id']}", headers=world["ngo_a"]).status_code == 404
    other = make_user(client, "donor2@example.org", ["food_donor"])
    assert client.put(f"/api/v1/food/donations/{draft['id']}", json=donation_body(), headers=other).status_code == 404
    assert client.post(f"/api/v1/food/donations/{draft['id']}/cancel", json={}, headers=other).status_code == 404


# --- Uploads ------------------------------------------------------------------------------
def png_bytes(w: int = 200, h: int = 150) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (20, 120, 60)).save(buf, format="PNG")
    return buf.getvalue()


def test_photo_upload_is_verified_and_attached(client: TestClient, world, fake_storage) -> None:  # type: ignore[no-untyped-def]
    data = png_bytes()
    ticket = client.post("/api/v1/uploads", headers=world["donor"],
                         json={"purpose": "food_photo", "content_type": "image/png", "size_bytes": len(data)}).json()
    key = ticket["upload_url"].split("/upload/")[1].split("?")[0]
    assert key.startswith("food_photo/") and key.endswith(".png")  # server-generated name
    fake_storage.put(key, data)
    done = client.post(f"/api/v1/uploads/{ticket['file_id']}/complete", headers=world["donor"]).json()
    assert done["status"] == "ready" and (done["width"], done["height"]) == (200, 150)

    d = create(client, world["donor"], photo_file_id=ticket["file_id"])
    assert d["photo_url"].startswith("https://storage.test/view/")


def test_fake_image_is_rejected_and_deleted(client: TestClient, world, fake_storage) -> None:  # type: ignore[no-untyped-def]
    ticket = client.post("/api/v1/uploads", headers=world["donor"],
                         json={"purpose": "food_photo", "content_type": "image/jpeg", "size_bytes": 100}).json()
    key = ticket["upload_url"].split("/upload/")[1].split("?")[0]
    fake_storage.put(key, b"<script>alert(1)</script>" * 4)
    res = client.post(f"/api/v1/uploads/{ticket['file_id']}/complete", headers=world["donor"])
    assert res.status_code == 422
    assert key in fake_storage.deleted
    assert client.post("/api/v1/food/donations", json=donation_body(photo_file_id=ticket["file_id"]),
                       headers=world["donor"]).status_code == 422


def test_upload_type_and_size_limits(client: TestClient, world, fake_storage) -> None:  # type: ignore[no-untyped-def]
    exe = client.post("/api/v1/uploads", headers=world["donor"],
                      json={"purpose": "food_photo", "content_type": "application/x-msdownload", "size_bytes": 100})
    assert exe.status_code == 422
    big = client.post("/api/v1/uploads", headers=world["donor"],
                      json={"purpose": "food_photo", "content_type": "image/png", "size_bytes": 50 * 1024 * 1024})
    assert big.status_code == 413


def test_cannot_attach_someone_elses_photo(client: TestClient, world, fake_storage) -> None:  # type: ignore[no-untyped-def]
    other = make_user(client, "donor2@example.org", ["food_donor"])
    data = png_bytes()
    ticket = client.post("/api/v1/uploads", headers=other,
                         json={"purpose": "food_photo", "content_type": "image/png", "size_bytes": len(data)}).json()
    fake_storage.put(ticket["upload_url"].split("/upload/")[1].split("?")[0], data)
    client.post(f"/api/v1/uploads/{ticket['file_id']}/complete", headers=other)
    res = client.post("/api/v1/food/donations", json=donation_body(photo_file_id=ticket["file_id"]), headers=world["donor"])
    assert res.status_code == 422
    assert client.post(f"/api/v1/uploads/{ticket['file_id']}/complete", headers=world["donor"]).status_code == 404


# --- Discovery & requests ----------------------------------------------------------------------
def test_unverified_ngo_cannot_discover_or_request(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    db.execute(update(Organization).values(verification_status="pending"))
    db.commit()
    assert client.get("/api/v1/food/discover", headers=world["ngo_a"]).json()["error"]["code"] == "ngo_not_verified"
    res = client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    assert res.status_code == 403


def test_discovery_respects_radius_and_hides_exact_address(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    near = client.get("/api/v1/food/discover", headers=world["ngo_a"]).json()
    assert [i["id"] for i in near["items"]] == [d["id"]]
    item = near["items"][0]
    assert item["location"] is None and item["pickup_notes"] is None  # private until accepted
    assert item["city"] == "Pune" and item["distance_km"] == 0.0 and item["can_request"] is True
    assert client.get("/api/v1/food/discover", headers=world["far"]).json()["items"] == []


def test_discovery_filters(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    create(client, world["donor"], title="Bread loaves", category="bakery", quantity=10, quantity_unit="items")
    create(client, world["donor"])
    by_cat = client.get("/api/v1/food/discover?category=bakery", headers=world["ngo_a"]).json()["items"]
    assert [i["title"] for i in by_cat] == ["Bread loaves"]
    by_qty = client.get("/api/v1/food/discover?min_quantity=20", headers=world["ngo_a"]).json()["items"]
    assert [i["quantity"] for i in by_qty] == [40]


def test_duplicate_and_category_mismatch_requests(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    first = client.post(f"/api/v1/food/donations/{d['id']}/requests", json={"message": "We can collect by 5pm"}, headers=world["ngo_a"])
    assert first.status_code == 201 and first.json()["status"] == "requested"
    dup = client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    assert dup.status_code == 409

    dairy = create(client, world["donor"], title="Milk packets", category="dairy", quantity=30, quantity_unit="packets")
    res = client.post(f"/api/v1/food/donations/{dairy['id']}/requests", json={}, headers=world["ngo_a"])
    assert res.json()["error"]["code"] == "category_not_accepted"


def test_accepting_one_request_rejects_the_rest(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_b"])
    detail = client.get(f"/api/v1/food/donations/{d['id']}", headers=world["donor"]).json()
    req_a, req_b = detail["requests"]

    accepted = client.post(f"/api/v1/food/requests/{req_a['id']}/accept", json={}, headers=world["donor"]).json()
    assert accepted["status"] == "accepted"
    statuses = {r["ngo_name"]: r["status"] for r in accepted["requests"]}
    assert statuses == {"Annapurna Food Bank": "accepted", "Second Helping": "rejected"}
    # The second request can't be accepted any more (no double claims).
    assert client.post(f"/api/v1/food/requests/{req_b['id']}/accept", json={}, headers=world["donor"]).status_code == 409
    assert accepted["accepted_ngo"]["name"] == "Annapurna Food Bank"

    # The accepted NGO now sees the exact address and donor contact; the other doesn't.
    a_view = client.get(f"/api/v1/food/donations/{d['id']}", headers=world["ngo_a"]).json()
    assert a_view["location"]["address_line"] == LOCATION["address_line"]
    assert a_view["donor_contact"]["phone"] == "+91 98765 43210"
    b_view = client.get(f"/api/v1/food/donations/{d['id']}", headers=world["ngo_b"]).json()
    assert b_view["location"] is None and b_view["donor_contact"] is None


def test_only_the_donor_can_accept(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    req = client.get("/api/v1/food/requests/mine", headers=world["ngo_a"]).json()[0]
    other_donor = make_user(client, "donor2@example.org", ["food_donor"])
    assert client.post(f"/api/v1/food/requests/{req['id']}/accept", json={}, headers=other_donor).status_code == 404


def test_rejecting_last_request_reopens_listing(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    req = client.get(f"/api/v1/food/donations/{d['id']}", headers=world["donor"]).json()["requests"][0]
    res = client.post(f"/api/v1/food/requests/{req['id']}/reject", json={"note": "Too far"}, headers=world["donor"]).json()
    assert res["status"] == "available"
    again = client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    assert again.json()["error"]["code"] == "request_declined"


def test_withdrawing_accepted_request_reopens_listing(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    req = client.get("/api/v1/food/requests/mine", headers=world["ngo_a"]).json()[0]
    client.post(f"/api/v1/food/requests/{req['id']}/accept", json={}, headers=world["donor"])
    res = client.post(f"/api/v1/food/requests/{req['id']}/withdraw", headers=world["ngo_a"]).json()
    assert res["status"] == "available"


# --- Pickup & completion ---------------------------------------------------------------------
def accepted_donation(client: TestClient, world) -> str:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    req = client.get("/api/v1/food/requests/mine", headers=world["ngo_a"]).json()[0]
    client.post(f"/api/v1/food/requests/{req['id']}/accept", json={}, headers=world["donor"])
    return d["id"]


def test_full_lifecycle_with_volunteer(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    donation_id = accepted_donation(client, world)
    candidates = client.get(f"/api/v1/food/donations/{donation_id}/volunteers", headers=world["ngo_a"]).json()
    assert len(candidates) == 1 and candidates[0]["available_today"]

    assigned = client.post(f"/api/v1/food/donations/{donation_id}/pickup",
                           json={"assignee_user_id": candidates[0]["user_id"]}, headers=world["ngo_a"]).json()
    assert assigned["status"] == "pickup_assigned" and assigned["pickup"]["assignee_name"] == candidates[0]["name"]
    assert assigned["pickup"]["assignee_is_ngo_team"] is False

    mine = client.get("/api/v1/food/pickups/mine", headers=world["volunteer"]).json()["items"]
    assert len(mine) == 1 and mine[0]["location"]["address_line"] == LOCATION["address_line"]
    assert mine[0]["accepted_ngo"]["name"] == "Annapurna Food Bank"

    # Volunteer hands it back, then the NGO reassigns.
    back = client.post(f"/api/v1/food/donations/{donation_id}/pickup/decline", headers=world["volunteer"]).json()
    assert back["status"] == "accepted"
    client.post(f"/api/v1/food/donations/{donation_id}/pickup", json={"assignee_user_id": candidates[0]["user_id"]}, headers=world["ngo_a"])

    # Steps must happen in order and only by the right people.
    assert client.post(f"/api/v1/food/donations/{donation_id}/delivered", headers=world["volunteer"]).status_code == 409
    assert client.post(f"/api/v1/food/donations/{donation_id}/picked-up", headers=world["ngo_b"]).status_code == 404
    assert client.post(f"/api/v1/food/donations/{donation_id}/picked-up", headers=world["volunteer"]).json()["status"] == "picked_up"
    assert client.post(f"/api/v1/food/donations/{donation_id}/delivered", headers=world["volunteer"]).json()["status"] == "delivered"
    assert client.post(f"/api/v1/food/donations/{donation_id}/complete", headers=world["volunteer"]).status_code == 403
    done = client.post(f"/api/v1/food/donations/{donation_id}/complete", headers=world["ngo_a"]).json()
    assert done["status"] == "completed"
    assert [e["action"] for e in done["timeline"]] == [
        "created", "published", "requested", "request_accepted", "pickup_assigned",
        "pickup_declined", "pickup_assigned", "picked_up", "delivered", "completed",
    ]

    summary = client.get("/api/v1/analytics/food/summary").json()
    assert summary["completed_donations"] == 1
    assert summary["quantity_by_unit"] == {"plates": 40}
    assert summary["estimated_meals"] == 40 and "Estimate" in summary["estimated_meals_note"]
    assert summary["participating_ngos"] == 1 and summary["completion_rate"] == 1.0
    assert client.get("/api/v1/food/impact/mine", headers=world["donor"]).json()["completed_donations"] == 1


def test_ngo_team_can_collect_itself(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    donation_id = accepted_donation(client, world)
    res = client.post(f"/api/v1/food/donations/{donation_id}/pickup", json={}, headers=world["ngo_a"]).json()
    assert res["pickup"]["assignee_is_ngo_team"] is True


def test_cannot_assign_random_users(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]
    donation_id = accepted_donation(client, world)
    from app.models.identity import User

    donor_id = db.scalar(select(User.id).where(User.email == "donor@example.org"))
    res = client.post(f"/api/v1/food/donations/{donation_id}/pickup", json={"assignee_user_id": str(donor_id)}, headers=world["ngo_a"])
    assert res.json()["error"]["code"] == "invalid_assignee"


def test_kg_donations_are_not_converted_to_meals(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"], title="Bread", category="bakery", quantity=12.5, quantity_unit="kg")
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    req = client.get("/api/v1/food/requests/mine", headers=world["ngo_a"]).json()[0]
    client.post(f"/api/v1/food/requests/{req['id']}/accept", json={}, headers=world["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/pickup", json={}, headers=world["ngo_a"])
    for step in ("picked-up", "delivered", "complete"):
        assert client.post(f"/api/v1/food/donations/{d['id']}/{step}", headers=world["ngo_a"]).status_code == 200
    summary = client.get("/api/v1/analytics/food/summary").json()
    assert summary["quantity_by_unit"] == {"kg": 12.5}
    assert summary["estimated_meals"] == 0  # no defined conversion for kg


# --- Expiry, cancellation, admin ------------------------------------------------------------
def test_listings_expire_after_deadline(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    donation = db.get(FoodDonation, __import__("uuid").UUID(d["id"]))
    donation.prepared_at = now() - timedelta(hours=6)
    donation.pickup_deadline = now() - timedelta(minutes=1)
    db.commit()
    view = client.get(f"/api/v1/food/donations/{d['id']}", headers=world["donor"]).json()
    assert view["status"] == "expired"
    assert view["requests"][0]["status"] == "cancelled"
    assert client.get("/api/v1/food/discover", headers=world["ngo_a"]).json()["items"] == []


def test_donor_cancels_and_requests_close(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=world["ngo_a"])
    res = client.post(f"/api/v1/food/donations/{d['id']}/cancel", json={"reason": "Staff took it home"}, headers=world["donor"]).json()
    assert res["status"] == "cancelled" and res["status_note"] == "Staff took it home"
    assert client.get("/api/v1/food/requests/mine", headers=world["ngo_a"]).json()[0]["status"] == "cancelled"


def test_admin_can_remove_listing(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    assert client.post(f"/api/v1/admin/food/donations/{d['id']}/remove", json={"reason": "Spam"}, headers=world["donor"]).status_code == 403
    auth_service.ensure_admin(db, "donor@example.org", None)
    res = client.post(f"/api/v1/admin/food/donations/{d['id']}/remove", json={"reason": "Duplicate listing"}, headers=world["donor"])
    assert res.json()["status"] == "rejected"


# --- Matching ---------------------------------------------------------------------------------
def test_matching_ranks_eligible_ngos_with_reasons(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"])
    matches = client.get(f"/api/v1/food/donations/{d['id']}/matches", headers=world["donor"]).json()
    names = [m["name"] for m in matches]
    assert "Delhi Meals" not in names  # outside its service radius
    assert set(names) == {"Annapurna Food Bank", "Second Helping"}
    assert any("km away" in r for r in matches[0]["reasons"])
    assert any("Accepts cooked meals" == r for r in matches[0]["reasons"])
    # Only the donor (or an admin) may see matches.
    assert client.get(f"/api/v1/food/donations/{d['id']}/matches", headers=world["ngo_a"]).status_code == 404


def test_matching_excludes_ngos_that_dont_accept_category(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = create(client, world["donor"], title="Milk", category="dairy", quantity=20, quantity_unit="packets")
    assert client.get(f"/api/v1/food/donations/{d['id']}/matches", headers=world["donor"]).json() == []


def test_food_categories_endpoint(client: TestClient) -> None:
    cats = client.get("/api/v1/food/categories").json()
    assert cats[0] == {"slug": "cooked_meals", "label": "Cooked meals"}
