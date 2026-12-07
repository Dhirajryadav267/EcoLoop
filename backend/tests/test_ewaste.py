"""E-waste: classification (with fallbacks), requests, recycler matching and lifecycle."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select, update

from app.core.config import get_settings
from app.main import create_app
from app.models.ewaste import AiPredictionLog, EwasteItem
from app.models.organization import Organization
from app.services import nvidia
from tests.helpers import LOCATION, RECYCLER, onboarding_payload

PASSWORD = "green-planet-42"
FAR = {**LOCATION, "city": "Delhi", "latitude": 28.6139, "longitude": 77.2090}


def make_user(client: TestClient, email: str, roles: list[str], **extra: Any) -> dict[str, str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": "X"})
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.post("/api/v1/auth/onboarding", json=onboarding_payload(roles, **extra), headers=headers).status_code == 200
    return headers


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (240, 180), (90, 90, 90)).save(buf, format="PNG")
    return buf.getvalue()


def upload(client: TestClient, headers: dict[str, str], fake_storage) -> str:  # type: ignore[no-untyped-def]
    data = png()
    t = client.post("/api/v1/uploads", headers=headers, json={"purpose": "ewaste_photo", "content_type": "image/png", "size_bytes": len(data)}).json()
    fake_storage.put(t["upload_url"].split("/upload/")[1].split("?")[0], data)
    assert client.post(f"/api/v1/uploads/{t['file_id']}/complete", headers=headers).json()["status"] == "ready"
    return t["file_id"]


@pytest.fixture
def world(client: TestClient, db):  # type: ignore[no-untyped-def]
    citizen = make_user(client, "citizen@example.org", ["citizen"])
    rec_a = make_user(client, "rec-a@example.org", ["recycler"])
    rec_b = make_user(client, "rec-b@example.org", ["recycler"], recycler={**RECYCLER, "name": "Phones Only", "accepted_ewaste_categories": ["mobile_phones"]})
    rec_far = make_user(client, "rec-far@example.org", ["recycler"], location=FAR, recycler={**RECYCLER, "name": "Delhi Recyclers"})
    db.execute(update(Organization).values(verification_status="verified"))
    db.commit()
    return {"citizen": citizen, "rec_a": rec_a, "rec_b": rec_b, "rec_far": rec_far}


@pytest.fixture
def vision(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    """Configure a vision model and script its replies."""
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setenv("NVIDIA_VISION_MODEL", "test/vision-model")
    get_settings.cache_clear()
    replies: list[Any] = []

    def fake_chat(messages, *, model, max_tokens=600, temperature=0.2):  # type: ignore[no-untyped-def]
        assert messages[0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return nvidia.ChatResult(text=reply, model=model, latency_ms=1234)

    monkeypatch.setattr(nvidia, "chat", fake_chat)
    yield replies
    get_settings.cache_clear()


def window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {"preferred_from": (now + timedelta(hours=2)).isoformat(), "preferred_to": (now + timedelta(days=2)).isoformat()}


def request_body(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"items": items, "pickup_location": LOCATION, "notes": "Gate 2", **window()}


# --- Classification ------------------------------------------------------------------------
def test_classification_suggests_but_never_decides(world, fake_storage, vision) -> None:  # type: ignore[no-untyped-def]
    vision.append('{"is_electronic": true, "predictions": [{"category": "laptops", "likelihood": 0.86}, '
                  '{"category": "tablets", "likelihood": 0.1}, {"category": "not-a-real-slug", "likelihood": 0.04}]}')
    with TestClient(create_app(get_settings())) as c:
        headers = world["citizen"]
        file_id = upload(c, headers, fake_storage)
        res = c.post("/api/v1/ewaste/classify", headers=headers, json={"file_id": file_id}).json()
    assert res["status"] == "ok" and res["predicted_category"] == "laptops"
    assert res["confidence"] == 0.86 and res["requires_manual_selection"] is False
    assert [t["category"] for t in res["top"]] == ["laptops", "tablets"]  # invalid slug dropped
    assert res["provider"] == "nvidia" and res["model_version"] == "test/vision-model"


def test_low_confidence_requires_manual_choice(world, fake_storage, vision) -> None:  # type: ignore[no-untyped-def]
    vision.append('{"is_electronic": true, "predictions": [{"category": "monitors", "likelihood": 0.4}]}')
    with TestClient(create_app(get_settings())) as c:
        file_id = upload(c, world["citizen"], fake_storage)
        res = c.post("/api/v1/ewaste/classify", headers=world["citizen"], json={"file_id": file_id}).json()
    assert res["status"] == "low_confidence" and res["requires_manual_selection"] is True
    assert res["predicted_category"] is None and res["top"][0]["category"] == "monitors"


@pytest.mark.parametrize("reply", ["sorry, I can't tell", nvidia.NvidiaUnavailable("http_429")])
def test_provider_failures_fall_back_to_manual(world, fake_storage, vision, reply, db) -> None:  # type: ignore[no-untyped-def]
    vision.append(reply)
    with TestClient(create_app(get_settings())) as c:
        file_id = upload(c, world["citizen"], fake_storage)
        res = c.post("/api/v1/ewaste/classify", headers=world["citizen"], json={"file_id": file_id})
    assert res.status_code == 200
    assert res.json()["status"] == "error" and res.json()["requires_manual_selection"] is True
    assert db.scalar(select(AiPredictionLog.status)) == "error"  # every attempt is logged


def test_classification_unavailable_without_model(client: TestClient, world, fake_storage) -> None:  # type: ignore[no-untyped-def]
    file_id = upload(client, world["citizen"], fake_storage)
    res = client.post("/api/v1/ewaste/classify", headers=world["citizen"], json={"file_id": file_id}).json()
    assert res["status"] == "unavailable" and res["provider"] == "none" and res["requires_manual_selection"]


# --- Requests -------------------------------------------------------------------------------
def test_request_stores_ai_and_user_categories_separately(world, fake_storage, vision, db) -> None:  # type: ignore[no-untyped-def]
    vision.append('{"is_electronic": true, "predictions": [{"category": "tablets", "likelihood": 0.9}]}')
    with TestClient(create_app(get_settings())) as c:
        h = world["citizen"]
        file_id = upload(c, h, fake_storage)
        pred = c.post("/api/v1/ewaste/classify", headers=h, json={"file_id": file_id}).json()
        # The user corrects the suggestion.
        body = request_body([{"photo_file_id": file_id, "prediction_id": pred["prediction_id"], "confirmed_category": "laptops",
                              "quantity": 1, "approx_weight_kg": 2.2, "condition": "not_working"},
                             {"confirmed_category": "chargers_adapters", "quantity": 3, "approx_weight_kg": 0.3}])
        res = c.post("/api/v1/ewaste/requests", headers=h, json=body)
    assert res.status_code == 201, res.text
    out = res.json()
    assert out["status"] == "user_confirmed"
    first = out["items"][0]
    assert (first["ai_predicted_category"], first["confirmed_category"], first["ai_agreed"]) == ("tablets", "laptops", False)
    assert out["items"][1]["ai_predicted_category"] is None and out["items"][1]["ai_agreed"] is None
    assert out["total_items"] == 4 and out["estimated_weight_kg"] == 3.1
    assert [e["action"] for e in out["timeline"]] == ["requested", "ai_classified", "user_confirmed"]
    item = db.scalar(select(EwasteItem).where(EwasteItem.confirmed_category == "laptops"))
    assert item.ai_confidence == 0.9


def test_client_cannot_forge_ai_prediction(world, fake_storage, client: TestClient) -> None:  # type: ignore[no-untyped-def]
    other = make_user(client, "citizen2@example.org", ["citizen"])
    file_id = upload(client, other, fake_storage)
    pred = client.post("/api/v1/ewaste/classify", headers=other, json={"file_id": file_id}).json()
    body = request_body([{"prediction_id": pred["prediction_id"], "confirmed_category": "laptops", "quantity": 1}])
    res = client.post("/api/v1/ewaste/requests", headers=world["citizen"], json=body)
    assert res.json()["error"]["code"] == "invalid_prediction"


def test_request_validation(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    h = world["citizen"]
    assert client.post("/api/v1/ewaste/requests", headers=h, json=request_body([])).status_code == 422
    bad_cat = client.post("/api/v1/ewaste/requests", headers=h, json=request_body([{"confirmed_category": "toasters", "quantity": 1}]))
    assert bad_cat.json()["error"]["code"] == "invalid_category"
    now = datetime.now(UTC)
    past = {**request_body([{"confirmed_category": "mice", "quantity": 1}]),
            "preferred_from": (now - timedelta(days=2)).isoformat(), "preferred_to": (now - timedelta(days=1)).isoformat()}
    assert client.post("/api/v1/ewaste/requests", headers=h, json=past).json()["error"]["code"] == "invalid_window"
    assert client.post("/api/v1/ewaste/requests", headers=world["rec_a"], json=request_body([{"confirmed_category": "mice", "quantity": 1}])).status_code == 403


def new_request(client: TestClient, world, items: list[dict] | None = None) -> str:  # type: ignore[no-untyped-def]
    items = items or [{"confirmed_category": "laptops", "quantity": 2, "approx_weight_kg": 2}]
    res = client.post("/api/v1/ewaste/requests", headers=world["citizen"], json=request_body(items))
    assert res.status_code == 201, res.text
    return res.json()["id"]


# --- Matching --------------------------------------------------------------------------------
def test_recycler_matching_explains_eligibility(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    rid = new_request(client, world)
    matches = client.get(f"/api/v1/ewaste/requests/{rid}/matches", headers=world["citizen"]).json()
    by_name = {m["name"]: m for m in matches}
    assert "Delhi Recyclers" not in by_name  # far outside any reasonable range
    assert by_name["GreenCircuit Recyclers"]["eligible"] is True
    assert "Accepts all your items" in by_name["GreenCircuit Recyclers"]["reasons"]
    assert by_name["Phones Only"]["eligible"] is False and by_name["Phones Only"]["missing_categories"] == ["laptops"]
    assert matches[0]["name"] == "GreenCircuit Recyclers"  # eligible first

    bad = client.post(f"/api/v1/ewaste/requests/{rid}/recycler", headers=world["citizen"],
                      json={"organization_id": by_name["Phones Only"]["organization_id"]})
    assert bad.json()["error"]["code"] == "recycler_not_eligible"


def test_unverified_recyclers_are_not_matched(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]
    db.execute(update(Organization).values(verification_status="pending"))
    db.commit()
    rid = new_request(client, world)
    assert client.get(f"/api/v1/ewaste/requests/{rid}/matches", headers=world["citizen"]).json() == []


# --- Lifecycle ---------------------------------------------------------------------------------
def matched(client: TestClient, world) -> str:  # type: ignore[no-untyped-def]
    rid = new_request(client, world)
    org = next(m for m in client.get(f"/api/v1/ewaste/requests/{rid}/matches", headers=world["citizen"]).json() if m["eligible"])
    res = client.post(f"/api/v1/ewaste/requests/{rid}/recycler", headers=world["citizen"], json={"organization_id": org["organization_id"]})
    assert res.json()["status"] == "matched"
    return rid


def test_full_collection_lifecycle(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    rid = matched(client, world)
    rec = world["rec_a"]
    incoming = client.get("/api/v1/ewaste/recycler/requests", headers=rec).json()["items"]
    assert len(incoming) == 1 and incoming[0]["location"] is None  # exact address hidden until accepted
    assert incoming[0]["citizen"] is None

    accepted = client.post(f"/api/v1/ewaste/requests/{rid}/accept", headers=rec).json()
    assert accepted["status"] == "accepted" and accepted["location"]["address_line"] == LOCATION["address_line"]
    assert accepted["citizen"]["phone"] == "+91 98765 43210"

    # Steps can't be skipped.
    assert client.post(f"/api/v1/ewaste/requests/{rid}/picked-up", headers=rec).status_code == 409
    when = (datetime.now(UTC) + timedelta(hours=5)).isoformat()
    sched = client.post(f"/api/v1/ewaste/requests/{rid}/schedule", headers=rec,
                        json={"scheduled_for": when, "collector_name": "Imran", "collector_phone": "+91 90000 11111"}).json()
    assert sched["status"] == "pickup_scheduled" and sched["pickup"]["collector_name"] == "Imran"
    citizen_view = client.get(f"/api/v1/ewaste/requests/{rid}", headers=world["citizen"]).json()
    assert citizen_view["pickup"]["collector_phone"] == "+91 90000 11111"
    assert citizen_view["recycler"]["name"] == "GreenCircuit Recyclers"

    assert client.post(f"/api/v1/ewaste/requests/{rid}/picked-up", headers=rec).json()["status"] == "picked_up"
    assert client.post(f"/api/v1/ewaste/requests/{rid}/cancel", headers=world["citizen"], json={}).status_code == 409
    got = client.post(f"/api/v1/ewaste/requests/{rid}/received", headers=rec, json={"received_weight_kg": 4.6}).json()
    assert got["status"] == "received_by_recycler" and got["received_weight_kg"] == 4.6
    for step, status in (("processing", "processing"), ("recycled", "recycled"), ("complete", "completed")):
        assert client.post(f"/api/v1/ewaste/requests/{rid}/{step}", headers=rec).json()["status"] == status

    timeline = [e["action"] for e in client.get(f"/api/v1/ewaste/requests/{rid}", headers=world["citizen"]).json()["timeline"]]
    assert timeline == ["requested", "user_confirmed", "matched", "accepted", "pickup_scheduled", "picked_up",
                        "received", "processing", "recycled", "completed"]
    summary = client.get("/api/v1/analytics/ewaste/summary").json()
    assert summary["completed_collections"] == 1 and summary["items_collected"] == 2
    assert summary["recycled_weight_kg"] == 4.6 and summary["items_by_category"] == {"laptops": 2}


def test_recycler_decline_returns_request_to_citizen(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    rid = matched(client, world)
    res = client.post(f"/api/v1/ewaste/requests/{rid}/reject", headers=world["rec_a"], json={"reason": "Van under repair"}).json()
    assert res["status"] == "rejected"
    view = client.get(f"/api/v1/ewaste/requests/{rid}", headers=world["citizen"]).json()
    assert "Van under repair" in view["status_note"] and view["recycler"] is None
    # The recycler no longer has access; the citizen can choose again.
    assert client.get(f"/api/v1/ewaste/requests/{rid}", headers=world["rec_a"]).status_code == 404
    org = next(m for m in client.get(f"/api/v1/ewaste/requests/{rid}/matches", headers=world["citizen"]).json() if m["eligible"])
    again = client.post(f"/api/v1/ewaste/requests/{rid}/recycler", headers=world["citizen"], json={"organization_id": org["organization_id"]})
    assert again.json()["status"] == "matched"


def test_other_users_cannot_see_or_act(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    rid = matched(client, world)
    other = make_user(client, "citizen2@example.org", ["citizen"])
    assert client.get(f"/api/v1/ewaste/requests/{rid}", headers=other).status_code == 404
    assert client.post(f"/api/v1/ewaste/requests/{rid}/cancel", headers=other, json={}).status_code == 404
    assert client.post(f"/api/v1/ewaste/requests/{rid}/accept", headers=world["rec_b"]).status_code == 404  # not their request
    assert client.get(f"/api/v1/ewaste/requests/{rid}/matches", headers=other).status_code == 404


def test_citizen_can_cancel_before_pickup(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    rid = matched(client, world)
    res = client.post(f"/api/v1/ewaste/requests/{rid}/cancel", headers=world["citizen"], json={"reason": "Sold it"}).json()
    assert res["status"] == "cancelled" and res["status_note"] == "Sold it"


def test_unverified_recycler_cannot_act(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]
    rid = matched(client, world)
    db.execute(update(Organization).values(verification_status="pending"))
    db.commit()
    res = client.post(f"/api/v1/ewaste/requests/{rid}/accept", headers=world["rec_a"])
    assert res.json()["error"]["code"] == "recycler_not_verified"


def test_categories_include_tablets(client: TestClient) -> None:
    slugs = [c["slug"] for c in client.get("/api/v1/ewaste/categories").json()]
    assert "tablets" in slugs and len(slugs) == 13


def test_answer_is_found_after_reasoning_text(world, fake_storage, vision) -> None:  # type: ignore[no-untyped-def]
    vision.append('Looking at the photo: a black adapter {green LED}, cables... Final answer:\n'
                  '{"is_electronic": true, "predictions": [{"category": "chargers_adapters", "likelihood": 0.9}]}')
    with TestClient(create_app(get_settings())) as c:
        file_id = upload(c, world["citizen"], fake_storage)
        res = c.post("/api/v1/ewaste/classify", headers=world["citizen"], json={"file_id": file_id}).json()
    assert res["status"] == "ok" and res["predicted_category"] == "chargers_adapters" and res["error_code"] is None


@pytest.mark.parametrize("weight", [0, -1.5])
def test_received_weight_must_be_positive(client: TestClient, world, weight: float) -> None:  # type: ignore[no-untyped-def]
    rid = matched(client, world)
    rec = world["rec_a"]
    client.post(f"/api/v1/ewaste/requests/{rid}/accept", headers=rec)
    when = (datetime.now(UTC) + timedelta(hours=5)).isoformat()
    client.post(f"/api/v1/ewaste/requests/{rid}/schedule", headers=rec, json={"scheduled_for": when})
    client.post(f"/api/v1/ewaste/requests/{rid}/picked-up", headers=rec)
    res = client.post(f"/api/v1/ewaste/requests/{rid}/received", headers=rec, json={"received_weight_kg": weight})
    assert res.status_code == 422
    assert client.get(f"/api/v1/ewaste/requests/{rid}", headers=rec).json()["status"] == "picked_up"
