"""Notifications: in-app for all activity; email only for account matters."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import get_settings
from app.main import create_app
from app.models.identity import User
from app.models.organization import Organization
from app.services import auth as auth_service
from app.services import notifications as notif_service
from tests.helpers import FAR_LOCATION, onboarding_payload
from tests.test_food import create as create_donation

PASSWORD = "green-planet-42"


def make_user(client: TestClient, email: str, roles: list[str], **extra: Any) -> dict[str, str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": "X"})
    h = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.post("/api/v1/auth/onboarding", json=onboarding_payload(roles, **extra), headers=h).status_code == 200
    return h


def titles(client: TestClient, headers: dict[str, str]) -> list[str]:
    return [n["title"] for n in client.get("/api/v1/notifications", headers=headers).json()["items"]]


def verify_orgs(db) -> None:  # type: ignore[no-untyped-def]
    db.execute(update(Organization).values(verification_status="verified"))
    db.commit()


@pytest.fixture
def people(client: TestClient, db):  # type: ignore[no-untyped-def]
    donor = make_user(client, "donor@example.org", ["food_donor"])
    ngo = make_user(client, "ngo@example.org", ["ngo"])
    ngo2 = make_user(client, "ngo2@example.org", ["ngo"], ngo={**onboarding_payload(["ngo"])["ngo"], "name": "Second Helping"})
    far = make_user(client, "far@example.org", ["ngo"], location=FAR_LOCATION, ngo={**onboarding_payload(["ngo"])["ngo"], "name": "Far Away"})
    verify_orgs(db)
    return {"donor": donor, "ngo": ngo, "ngo2": ngo2, "far": far}


def test_new_listing_notifies_nearby_ngos_only(client: TestClient, people) -> None:  # type: ignore[no-untyped-def]
    d = create_donation(client, people["donor"])
    expected = "New donation near you: Veg biryani from lunch buffet"
    assert titles(client, people["ngo"]) == [expected]
    assert titles(client, people["ngo2"]) == [expected]
    assert titles(client, people["far"]) == []  # outside its service area
    assert titles(client, people["donor"]) == []
    item = client.get("/api/v1/notifications", headers=people["ngo"]).json()["items"][0]
    assert item["link"] == f"/food/donations/{d['id']}" and "40 plates of cooked meals in Pune" in item["body"]


def test_drafts_do_not_notify(client: TestClient, people) -> None:  # type: ignore[no-untyped-def]
    create_donation(client, people["donor"], publish=False)
    assert titles(client, people["ngo"]) == []


def test_request_and_decision_notifications(client: TestClient, people) -> None:  # type: ignore[no-untyped-def]
    d = create_donation(client, people["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={"message": "We can come at 5"}, headers=people["ngo"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=people["ngo2"])
    assert titles(client, people["donor"]) == [
        "Second Helping requested “Veg biryani from lunch buffet”",
        "Annapurna Food Bank requested “Veg biryani from lunch buffet”",
    ]
    req = client.get("/api/v1/food/requests/mine", headers=people["ngo"]).json()[0]
    client.post(f"/api/v1/food/requests/{req['id']}/accept", json={}, headers=people["donor"])
    assert titles(client, people["ngo"])[0] == "Your request for “Veg biryani from lunch buffet” was accepted"
    assert titles(client, people["ngo2"])[0] == "“Veg biryani from lunch buffet” went to another organization"


def test_unread_count_and_marking_read(client: TestClient, people) -> None:  # type: ignore[no-untyped-def]
    d = create_donation(client, people["donor"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=people["ngo"])
    client.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=people["ngo2"])
    assert client.get("/api/v1/notifications/unread-count", headers=people["donor"]).json() == {"unread": 2}
    first = client.get("/api/v1/notifications", headers=people["donor"]).json()["items"][0]
    # Another user can't mark it.
    client.post(f"/api/v1/notifications/{first['id']}/read", headers=people["ngo"])
    assert client.get("/api/v1/notifications/unread-count", headers=people["donor"]).json() == {"unread": 2}
    assert client.post(f"/api/v1/notifications/{first['id']}/read", headers=people["donor"]).json() == {"unread": 1}
    assert client.post("/api/v1/notifications/read-all", headers=people["donor"]).json() == {"unread": 0}
    assert client.get("/api/v1/notifications?unread_only=true", headers=people["donor"]).json()["items"] == []


def test_partner_submission_notifies_admins(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    admin = make_user(client, "admin@example.org", ["citizen"])
    auth_service.ensure_admin(db, "admin@example.org", None)
    make_user(client, "ngo@example.org", ["ngo"])
    assert titles(client, admin) == ["New NGO to verify: Annapurna Food Bank"]


def test_verification_decision_notifies_owner(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    owner = make_user(client, "ngo@example.org", ["ngo"])
    admin = make_user(client, "admin@example.org", ["citizen"])
    auth_service.ensure_admin(db, "admin@example.org", None)
    org_id = db.scalar(select(Organization.id))
    client.post(f"/api/v1/admin/organizations/{org_id}/decision", headers=admin, json={"decision": "verified"})
    assert titles(client, owner) == ["Annapurna Food Bank is verified"]


# --- Email: account matters only --------------------------------------------------------
@pytest.fixture
def smtp(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("SMTP_HOST", "smtp.example.org")
    monkeypatch.setenv("SMTP_FROM", "EcoLoop <noreply@example.org>")
    get_settings.cache_clear()
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(notif_service, "send_email", lambda to, subject, body: sent.append((to, subject, body)) or True)
    yield sent
    get_settings.cache_clear()


def test_activity_is_never_emailed(smtp, db) -> None:  # type: ignore[no-untyped-def]
    with TestClient(create_app(get_settings())) as c:
        donor = make_user(c, "donor@example.org", ["food_donor"])
        ngo = make_user(c, "ngo@example.org", ["ngo"])
        verify_orgs(db)
        smtp.clear()  # ignore the two confirmation emails from registration
        d = create_donation(c, donor)
        c.post(f"/api/v1/food/donations/{d['id']}/requests", json={}, headers=ngo)
        assert titles(c, donor) and titles(c, ngo)  # in-app notifications exist
    assert smtp == []


def test_registration_sends_confirmation_email(smtp, db) -> None:  # type: ignore[no-untyped-def]
    with TestClient(create_app(get_settings())) as c:
        res = c.post("/api/v1/auth/register", json={"email": "new@example.org", "password": PASSWORD, "full_name": "New"})
        assert res.json()["user"]["email_verified"] is False
        (to, subject, body), = smtp
        assert to == "new@example.org" and subject == "Confirm your EcoLoop email address"
        token = body.split("token=")[1].split()[0]
        assert c.post("/api/v1/auth/email/verify", json={"token": token}).status_code == 200
        assert c.post("/api/v1/auth/email/verify", json={"token": token}).status_code == 400  # single use
    assert db.scalar(select(User.email_verified).where(User.email == "new@example.org")) is True


def test_resend_confirmation_invalidates_old_link(smtp) -> None:  # type: ignore[no-untyped-def]
    with TestClient(create_app(get_settings())) as c:
        res = c.post("/api/v1/auth/register", json={"email": "new@example.org", "password": PASSWORD, "full_name": "New"})
        h = {"Authorization": f"Bearer {res.json()['access_token']}"}
        old = smtp[0][2].split("token=")[1].split()[0]
        assert c.post("/api/v1/auth/email/resend", headers=h).status_code == 200
        new = smtp[1][2].split("token=")[1].split()[0]
        assert c.post("/api/v1/auth/email/verify", json={"token": old}).status_code == 400
        assert c.post("/api/v1/auth/email/verify", json={"token": new}).status_code == 200
        assert "already confirmed" in c.post("/api/v1/auth/email/resend", headers=h).json()["message"]


def test_password_change_is_emailed_and_notified(smtp) -> None:  # type: ignore[no-untyped-def]
    with TestClient(create_app(get_settings())) as c:
        h = make_user(c, "user@example.org", ["citizen"])
        smtp.clear()
        c.post("/api/v1/auth/password/change", headers=h, json={"current_password": PASSWORD, "new_password": "brand-new-pass-9"})
        assert titles(c, h) == ["Your password was changed"]
    assert [(to, subject) for to, subject, _ in smtp] == [("user@example.org", "EcoLoop: Your password was changed")]


def test_route_requires_configuration(client: TestClient) -> None:
    h = make_user(client, "user@example.org", ["citizen"])
    res = client.get("/api/v1/geo/route?from_lat=18.5&from_lon=73.8&to_lat=18.6&to_lon=73.9", headers=h)
    assert res.status_code == 503 and res.json()["error"]["code"] == "routing_unavailable"


def test_api_responses_are_not_cached(client):
    r = client.get("/api/v1/health")
    assert r.headers["cache-control"] == "no-store"
