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


def test_ewaste_is_visible_to_everyone_with_limited_detail(client: TestClient, fake_storage) -> None:  # type: ignore[no-untyped-def]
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
    assert len(own) == 1 and own[0]["image_url"] and own[0]["mine"] is True and own[0]["author"] == "You"
    assert own[0]["approximate"] is False and own[0]["link"]
    # Another member sees the post and photo, but only an approximate area, no link and a first name.
    seen = client.get("/api/v1/feed/nearby?kinds=ewaste", headers=other).json()["items"]
    assert len(seen) == 1 and seen[0]["image_url"] and seen[0]["mine"] is False
    assert seen[0]["approximate"] is True and seen[0]["link"] is None and seen[0]["author"] == "Asha"


def test_ewaste_for_recyclers_admins_and_everywhere(client: TestClient, db, fake_storage) -> None:  # type: ignore[no-untyped-def]
    from datetime import UTC, datetime, timedelta

    from app.services import auth as auth_service
    from tests.helpers import LOCATION

    citizen = make_user(client, "citizen@example.org", ["citizen"])
    recycler = make_user(client, "recycler@example.org", ["recycler"])
    far_recycler = make_user(client, "far-recycler@example.org", ["recycler"], location=FAR_LOCATION)
    admin = make_user(client, "root@example.org", ["citizen"])
    auth_service.ensure_admin(db, "root@example.org", None)
    db.execute(update(Organization).values(verification_status="verified"))
    db.commit()
    fid = photo(client, citizen, fake_storage, "ewaste_photo")
    now = datetime.now(UTC)
    created = client.post("/api/v1/ewaste/requests", headers=citizen, json={
        "items": [{"photo_file_id": fid, "confirmed_category": "laptops", "quantity": 1}], "pickup_location": LOCATION,
        "preferred_from": (now + timedelta(hours=2)).isoformat(), "preferred_to": (now + timedelta(days=1)).isoformat()})
    assert created.status_code == 201, created.text

    seen = client.get("/api/v1/feed/nearby?kinds=ewaste", headers=recycler).json()["items"]
    assert len(seen) == 1 and seen[0]["image_url"] and seen[0]["approximate"] is True and seen[0]["link"] is None
    assert seen[0]["subtitle"].endswith("for recycling")
    assert client.get("/api/v1/feed/nearby?kinds=ewaste", headers=far_recycler).json()["items"] == []
    # "Everywhere" ignores distance.
    anywhere = client.get("/api/v1/feed/nearby?kinds=ewaste&everywhere=true", headers=far_recycler).json()
    assert anywhere["radius_km"] is None and len(anywhere["items"]) == 1

    as_admin = client.get("/api/v1/feed/nearby?kinds=ewaste", headers=admin).json()["items"]
    assert len(as_admin) == 1 and as_admin[0]["approximate"] is False and as_admin[0]["link"].startswith("/ewaste/requests/")


def test_feed_needs_location_and_sign_in(client: TestClient) -> None:
    assert client.get("/api/v1/feed/nearby").status_code == 401
