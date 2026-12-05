"""AI assistance: grounded suggestions, fallbacks, privacy and monitoring."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.services import nvidia
from tests.helpers import onboarding_payload

PASSWORD = "green-planet-42"
TEXT = "Leftover veg biryani from today's lunch buffet, around 40 plates, packed in steel containers. Pick up before 9pm."


def make_user(client: TestClient, email: str, roles: list[str]) -> dict[str, str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": "X"})
    h = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.post("/api/v1/auth/onboarding", json=onboarding_payload(roles), headers=h).status_code == 200
    return h


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setenv("NVIDIA_MODEL", "test/text-model")
    get_settings.cache_clear()
    calls: list[list[dict[str, Any]]] = []
    replies: list[Any] = []

    def fake_chat(messages, *, model, max_tokens=600, temperature=0.2):  # type: ignore[no-untyped-def]
        calls.append(messages)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return nvidia.ChatResult(text=reply, model=model, latency_ms=800)

    monkeypatch.setattr(nvidia, "chat", fake_chat)
    yield {"calls": calls, "replies": replies}
    get_settings.cache_clear()


def test_rules_fallback_extracts_only_stated_facts(client: TestClient) -> None:
    h = make_user(client, "donor@example.org", ["food_donor"])
    res = client.post("/api/v1/ai/food-listing", headers=h, json={"text": TEXT}).json()
    assert res["source"] == "rules"
    assert (res["category"], res["diet"], res["quantity"], res["quantity_unit"]) == ("cooked_meals", "veg", 40, "plates")
    # Times and storage are never filled in; the donor is asked instead.
    assert {"prepared_at", "storage_method", "pickup_deadline"} <= set(res["missing"])
    assert any("prepared" in q for q in res["questions"])


def test_ai_suggestions_are_checked_against_the_text(model) -> None:  # type: ignore[no-untyped-def]
    # The model invents a quantity and a diet that the donor never wrote.
    model["replies"].append('{"title": "Veg biryani (40 plates)", "description": "Veg biryani from a lunch buffet.", '
                            '"category": "cooked_meals", "diet": "non_veg", "quantity": 55, "quantity_unit": "plates", '
                            '"prepared_at": "12:30", "storage": "refrigerated"}')
    with TestClient(create_app(get_settings())) as c:
        h = make_user(c, "donor@example.org", ["food_donor"])
        res = c.post("/api/v1/ai/food-listing", headers=h, json={"text": TEXT}).json()
    assert res["source"] == "ai" and res["category"] == "cooked_meals"
    assert res["quantity"] is None  # 55 isn't in the donor's text
    assert res["diet"] is None  # "non_veg" isn't supported by the text
    assert "prepared_at" in res["missing"] and "prepared_at" not in res  # never passed through
    prompt = model["calls"][0][0]["content"]
    assert "Never add preparation times" in prompt and TEXT in prompt


def test_ai_failure_falls_back_to_rules(model) -> None:  # type: ignore[no-untyped-def]
    model["replies"].append(nvidia.NvidiaUnavailable("http_503"))
    with TestClient(create_app(get_settings())) as c:
        h = make_user(c, "donor@example.org", ["food_donor"])
        res = c.post("/api/v1/ai/food-listing", headers=h, json={"text": TEXT}).json()
    assert res["source"] == "rules" and res["quantity"] == 40 and "isn't available" in res["notice"]


def test_listing_assist_is_for_donors_only(client: TestClient) -> None:
    h = make_user(client, "citizen@example.org", ["citizen"])
    assert client.post("/api/v1/ai/food-listing", headers=h, json={"text": TEXT}).status_code == 403


def test_assistant_faq_fallback(client: TestClient) -> None:
    h = make_user(client, "citizen@example.org", ["citizen"])
    res = client.post("/api/v1/ai/assistant", headers=h, json={"messages": [{"role": "user", "content": "How do I recycle my old phone?"}]}).json()
    assert res["source"] == "faq" and "New collection request" in res["answer"]


def test_assistant_gets_no_private_data(model) -> None:  # type: ignore[no-untyped-def]
    model["replies"].append("You can request a collection from your dashboard.")
    with TestClient(create_app(get_settings())) as c:
        h = make_user(c, "citizen@example.org", ["citizen"])
        res = c.post("/api/v1/ai/assistant", headers=h, json={"messages": [{"role": "user", "content": "Where is my pickup?"}]}).json()
    assert res == {"answer": "You can request a collection from your dashboard.", "source": "ai"}
    sent = str(model["calls"][0])
    assert "citizen@example.org" not in sent and "+91 98765 43210" not in sent and "12 MG Road" not in sent
    assert "no access to any user's account" in sent


def test_assistant_validates_conversation(client: TestClient) -> None:
    h = make_user(client, "citizen@example.org", ["citizen"])
    bad = client.post("/api/v1/ai/assistant", headers=h, json={"messages": [{"role": "assistant", "content": "hi"}]})
    assert bad.status_code == 422
    assert client.post("/api/v1/ai/assistant", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 401


def test_ewaste_guide(client: TestClient) -> None:
    g = client.get("/api/v1/ewaste/guide/batteries").json()
    assert any("Tape over the terminals" in s for s in g["before_pickup"])
    assert client.get("/api/v1/ewaste/guide/toasters").status_code == 404


def test_ai_status_for_admins(model, db) -> None:  # type: ignore[no-untyped-def]
    from app.services import auth as auth_service

    model["replies"].append('{"title": "Bread", "description": "Bread", "category": "bakery", "diet": null, "quantity": null, "quantity_unit": null}')
    with TestClient(create_app(get_settings())) as c:
        h = make_user(c, "donor@example.org", ["food_donor"])
        c.post("/api/v1/ai/food-listing", headers=h, json={"text": "Some fresh bread loaves from the bakery"})
        assert c.get("/api/v1/admin/ai/status", headers=h).status_code == 403
        auth_service.ensure_admin(db, "donor@example.org", None)
        status = c.get("/api/v1/admin/ai/status", headers=h).json()
    assert status["text_model"] == "test/text-model" and status["text_configured"] is True
    assert {"task": "food_listing_assist", "status": "ok", "count": 1, "avg_latency_ms": 800.0} in status["stats"]
