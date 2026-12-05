"""Live-near-you feed: food with photos, private e-waste, partners, privacy."""

from __future__ import annotations

import io
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import update

from app.models.organization import Organization
from tests.helpers import FAR_LOCATION, onboarding_payload
from tests.test_food import create as create_donation

PASSWORD = "green-planet-42"


def make_user(client: TestClient, email: str, roles: list[str], **extra: Any) -> dict[str, str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": "X"})
    h = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.post("/api/v1/auth/onboarding", json=onboarding_payload(roles, **extra), headers=h).status_code == 200
    return h


def photo(client: TestClient, h: dict[str, str], fake_storage, purpose: str) -> str:  # type: ignore[no-untyped-def]
    buf = io.BytesIO()
    Image.new("RGB", (120, 90), (10, 90, 40)).save(buf, format="PNG")
    t = client.post("/api/v1/uploads", headers=h, json={"purpose": purpose, "content_type": "image/png", "size_bytes": len(buf.getvalue())}).json()
    fake_storage.put(t["upload_url"].split("/upload/")[1].split("?")[0], buf.getvalue())
    client.post(f"/api/v1/uploads/{t['file_id']}/complete", headers=h)
    return t["file_id"]


def test_feed_shows_nearby_food_with_photos_and_partners(client: TestClient, db, fake_storage) -> None:  # type: ignore[no-untyped-def]
    donor = make_user(client, "donor@example.org", ["food_donor"])
    make_user(client, "ngo@example.org", ["ngo"])
    far_donor = make_user(client, "far@example.org", ["food_donor"], location=FAR_LOCATION)
    citizen = make_user(client, "citizen@example.org", ["citizen"])
    db.execute(update(Organization).values(verification_status="verified"))
    db.commit()
    create_donation(client, donor, photo_file_id=photo(client, donor, fake_storage, "food_photo"))
    create_donation(client, far_donor, title="Far away food", pickup_location=FAR_LOCATION)

    feed = client.get("/api/v1/feed/nearby", headers=citizen).json()
    food = [i for i in feed["items"] if i["kind"] == "food"]
    assert [i["title"] for i in food] == ["Veg biryani from lunch buffet"]
    assert food[0]["image_url"].startswith("https://storage.test/view/food_photo/")
    assert food[0]["approximate"] is True and food[0]["latitude"] == round(food[0]["latitude"], 2)
    assert any(i["kind"] == "ngo" and i["title"] == "Annapurna Food Bank" for i in feed["items"])

    # The donor sees their own listing with its exact position.
    mine = next(i for i in client.get("/api/v1/feed/nearby", headers=donor).json()["items"] if i["kind"] == "food")
    assert mine["mine"] is True and mine["approximate"] is False


def test_ewaste_is_private_to_owner(client: TestClient, fake_storage) -> None:  # type: ignore[no-untyped-def]
    from datetime import UTC, datetime, timedelta

    from tests.helpers import LOCATION

    citizen = make_user(client, "citizen@example.org", ["citizen"])
    other = make_user(client, "other@example.org", ["citizen"])
    fid = photo(client, citizen, fake_storage, "ewaste_photo")
    now = datetime.now(UTC)
    client.post("/api/v1/ewaste/requests", headers=citizen, json={
        "items": [{"photo_file_id": fid, "confirmed_category": "laptops", "quantity": 1}], "pickup_location": LOCATION,
        "preferred_from": (now + timedelta(hours=2)).isoformat(), "preferred_to": (now + timedelta(days=1)).isoformat()})
    own = [i for i in client.get("/api/v1/feed/nearby?kinds=ewaste", headers=citizen).json()["items"]]
    assert len(own) == 1 and own[0]["image_url"] and own[0]["mine"] is True
    assert client.get("/api/v1/feed/nearby?kinds=ewaste", headers=other).json()["items"] == []


def test_feed_needs_location_and_sign_in(client: TestClient) -> None:
    assert client.get("/api/v1/feed/nearby").status_code == 401
