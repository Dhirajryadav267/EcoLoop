"""Administration: access control, users, monitoring, audit, categories, settings."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.services import auth as auth_service
from tests.helpers import onboarding_payload
from tests.test_food import create as create_donation

PASSWORD = "green-planet-42"


def make_user(client: TestClient, email: str, roles: list[str], **extra: Any) -> dict[str, str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": email.split("@")[0]})
    h = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.post("/api/v1/auth/onboarding", json=onboarding_payload(roles, **extra), headers=h).status_code == 200
    return h


@pytest.fixture
def admin(client: TestClient, db) -> dict[str, str]:  # type: ignore[no-untyped-def]
    h = make_user(client, "root@example.org", ["citizen"])
    auth_service.ensure_admin(db, "root@example.org", None)
    return h


def user_id(client: TestClient, admin: dict[str, str], email: str) -> str:
    return client.get(f"/api/v1/admin/users?q={email}", headers=admin).json()["items"][0]["id"]


@pytest.mark.parametrize("path", ["/api/v1/admin/overview", "/api/v1/admin/users", "/api/v1/admin/audit",
                                  "/api/v1/admin/categories/food", "/api/v1/admin/settings", "/api/v1/admin/food/donations"])
def test_admin_endpoints_require_admin(client: TestClient, path: str) -> None:
    h = make_user(client, "user@example.org", ["citizen"])
    assert client.get(path, headers=h).status_code == 403
    assert client.get(path).status_code == 401


def test_overview_counts_from_records(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    donor = make_user(client, "donor@example.org", ["food_donor"])
    make_user(client, "ngo@example.org", ["ngo"])
    create_donation(client, donor)
    o = client.get("/api/v1/admin/overview", headers=admin).json()
    assert o["users_total"] == 3
    assert o["users_by_role"]["food_donor"] == 1 and o["users_by_role"]["admin"] == 1
    assert o["organizations"] == {"ngo_pending": 1, "food_business_pending": 1}
    assert o["donations_by_status"] == {"available": 1}
    assert len(o["series"]) == 30 and o["series"][-1]["new_users"] == 3


def test_ai_summary_falls_back_to_rules(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    res = client.post("/api/v1/admin/ai/summary", headers=admin).json()
    assert res["source"] == "rules" and "1 users" in res["summary"]


def test_search_and_disable_user(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    make_user(client, "target@example.org", ["citizen"])
    found = client.get("/api/v1/admin/users?q=TARGET", headers=admin).json()
    assert found["total"] == 1 and found["items"][0]["email"] == "target@example.org"
    uid = found["items"][0]["id"]

    res = client.post(f"/api/v1/admin/users/{uid}/status", headers=admin, json={"active": False, "reason": "QA account"})
    assert res.json()["is_active"] is False
    login = client.post("/api/v1/auth/login", json={"email": "target@example.org", "password": PASSWORD})
    assert login.status_code == 403 and login.json()["error"]["code"] == "account_disabled"
    assert client.get("/api/v1/admin/users?active=false", headers=admin).json()["total"] == 1

    client.post(f"/api/v1/admin/users/{uid}/status", headers=admin, json={"active": True})
    assert client.post("/api/v1/auth/login", json={"email": "target@example.org", "password": PASSWORD}).status_code == 200


def test_disabling_revokes_sessions(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    target = make_user(client, "target@example.org", ["citizen"])
    uid = user_id(client, admin, "target@example.org")
    client.post(f"/api/v1/admin/users/{uid}/status", headers=admin, json={"active": False})
    assert client.get("/api/v1/auth/me", headers=target).status_code == 403


def test_admin_cannot_lock_themselves_out(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    me = user_id(client, admin, "root@example.org")
    assert client.post(f"/api/v1/admin/users/{me}/status", headers=admin, json={"active": False}).status_code == 422
    assert client.post(f"/api/v1/admin/users/{me}/roles", headers=admin, json={"remove": ["admin"]}).status_code == 422


def test_change_roles_and_notify(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    target = make_user(client, "target@example.org", ["citizen"])
    uid = user_id(client, admin, "target@example.org")
    res = client.post(f"/api/v1/admin/users/{uid}/roles", headers=admin, json={"add": ["volunteer"], "remove": ["citizen"]}).json()
    assert res["roles"] == ["volunteer"]
    note = client.get("/api/v1/notifications", headers=target).json()["items"][0]
    assert note["title"] == "Your EcoLoop roles were updated" and "volunteer" in note["body"]


def test_audit_log_records_and_filters(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    donor = make_user(client, "donor@example.org", ["food_donor"])
    d = create_donation(client, donor)
    page = client.get("/api/v1/admin/audit?action=food.", headers=admin).json()
    assert [e["action"] for e in page["items"]] == ["food.published", "food.created"]
    assert page["items"][0]["actor_email"] == "donor@example.org" and page["items"][0]["entity_id"] == d["id"]
    by_actor = client.get("/api/v1/admin/audit?actor=donor@", headers=admin).json()["items"]
    assert by_actor and all(e["actor_email"] == "donor@example.org" for e in by_actor)
    first = client.get("/api/v1/admin/audit?limit=2", headers=admin).json()
    assert first["next_before"] is not None
    more = client.get(f"/api/v1/admin/audit?limit=2&before={first['next_before']}", headers=admin).json()
    assert {e["id"] for e in more["items"]}.isdisjoint({e["id"] for e in first["items"]})


def test_categories_management(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    created = client.post("/api/v1/admin/categories/ewaste", headers=admin, json={"slug": "game_consoles", "label": "Game consoles"})
    assert created.status_code == 201
    assert any(c["slug"] == "game_consoles" for c in client.get("/api/v1/ewaste/categories").json())
    assert client.post("/api/v1/admin/categories/ewaste", headers=admin, json={"slug": "game_consoles", "label": "Consoles"}).status_code == 409

    client.patch("/api/v1/admin/categories/food/beverages", headers=admin, json={"is_active": False})
    assert all(c["slug"] != "beverages" for c in client.get("/api/v1/food/categories").json())
    donor = make_user(client, "donor@example.org", ["food_donor"])
    from tests.test_food import donation_body

    res = client.post("/api/v1/food/donations", headers=donor, json=donation_body(category="beverages"))
    assert res.json()["error"]["code"] == "invalid_category"
    client.patch("/api/v1/admin/categories/food/beverages", headers=admin, json={"is_active": True})


def test_settings_validate_and_apply(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    listed = {s["key"]: s for s in client.get("/api/v1/admin/settings", headers=admin).json()}
    assert listed["food_matching_weights"]["value"] == {"distance": 0.5, "capacity": 0.3, "load": 0.2}
    bad = client.put("/api/v1/admin/settings/food_matching_weights", headers=admin, json={"value": {"distance": 1}})
    assert bad.status_code == 422
    ok = client.put("/api/v1/admin/settings/food_matching_weights", headers=admin,
                    json={"value": {"distance": 1, "capacity": 0, "load": 0}})
    assert ok.json()["value"] == {"distance": 1.0, "capacity": 0.0, "load": 0.0}
    assert client.put("/api/v1/admin/settings/secret_key", headers=admin, json={"value": {"a": 1}}).status_code == 404


def test_monitoring_lists(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    donor = make_user(client, "donor@example.org", ["food_donor"])
    create_donation(client, donor)
    create_donation(client, donor, publish=False)
    assert client.get("/api/v1/admin/food/donations", headers=admin).json()["total"] == 2
    assert client.get("/api/v1/admin/food/donations?status=draft", headers=admin).json()["total"] == 1
    assert client.get("/api/v1/admin/ewaste/requests", headers=admin).json()["total"] == 0
