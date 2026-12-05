"""Account deletion: 30-day restore window, then permanent erasure."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.core.security import utcnow
from app.models.food import FoodDonation, ImpactRecord
from app.models.identity import OAuthAccount, User
from app.services import accounts
from app.services import auth as auth_service
from tests.helpers import onboarding_payload
from tests.test_food import create as create_donation

PASSWORD = "green-planet-42"


def make_user(client: TestClient, email: str, roles: list[str], **extra: Any) -> dict[str, str]:
    res = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": email.split("@")[0]})
    h = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.post("/api/v1/auth/onboarding", json=onboarding_payload(roles, **extra), headers=h).status_code == 200
    return h


def login(client: TestClient, email: str):  # type: ignore[no-untyped-def]
    return client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})


@pytest.fixture
def admin(client: TestClient, db) -> dict[str, str]:  # type: ignore[no-untyped-def]
    h = make_user(client, "root@example.org", ["citizen"])
    auth_service.ensure_admin(db, "root@example.org", None)
    return h


def uid(client: TestClient, admin: dict[str, str], email: str) -> str:
    return client.get(f"/api/v1/admin/users?q={email}", headers=admin).json()["items"][0]["id"]


def test_admin_delete_and_restore(client: TestClient, admin, db) -> None:  # type: ignore[no-untyped-def]
    target = make_user(client, "donor@example.org", ["food_donor"])
    d = create_donation(client, target)
    user_id = uid(client, admin, "donor@example.org")

    res = client.post(f"/api/v1/admin/users/{user_id}/delete", headers=admin, json={"reason": "Duplicate account"}).json()
    assert res["deleted_at"] and res["purge_on"] and res["deleted_by_self"] is False
    # Signed out everywhere, can't sign in, open listings cancelled.
    assert client.get("/api/v1/auth/me", headers=target).json()["error"]["code"] == "account_deleted"
    assert login(client, "donor@example.org").json()["error"]["code"] == "account_deleted"
    assert db.scalar(select(FoodDonation.status).where(FoodDonation.id == uuid.UUID(d["id"]))) == "cancelled"
    assert client.get("/api/v1/admin/users?deleted=true", headers=admin).json()["total"] == 1
    # The email can't be registered again during the window.
    again = client.post("/api/v1/auth/register", json={"email": "donor@example.org", "password": PASSWORD, "full_name": "X"})
    assert again.status_code == 409 and "recently deleted" in again.json()["error"]["message"]

    restored = client.post(f"/api/v1/admin/users/{user_id}/restore", headers=admin).json()
    assert restored["deleted_at"] is None
    assert login(client, "donor@example.org").status_code == 200


def test_admin_cannot_delete_self(client: TestClient, admin) -> None:  # type: ignore[no-untyped-def]
    me = uid(client, admin, "root@example.org")
    assert client.post(f"/api/v1/admin/users/{me}/delete", headers=admin, json={}).status_code == 422


def test_self_delete_and_cancel_by_signing_in(client: TestClient) -> None:
    h = make_user(client, "me@example.org", ["citizen"])
    assert client.post("/api/v1/auth/delete-account", headers=h, json={"confirm": "yes", "password": PASSWORD}).status_code == 422
    assert client.post("/api/v1/auth/delete-account", headers=h, json={"confirm": "DELETE", "password": "wrong-pass-1"}).status_code == 400
    ok = client.post("/api/v1/auth/delete-account", headers=h, json={"confirm": "DELETE", "password": PASSWORD})
    assert ok.status_code == 200
    assert client.get("/api/v1/auth/me", headers=h).status_code == 403
    # Signing in within 30 days restores a self-deleted account.
    res = login(client, "me@example.org")
    assert res.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {res.json()['access_token']}"}).status_code == 200


def test_restore_window_and_permanent_purge(client: TestClient, admin, db) -> None:  # type: ignore[no-untyped-def]
    target = make_user(client, "donor@example.org", ["food_donor"])
    create_donation(client, target)
    user_id = uid(client, admin, "donor@example.org")
    db.add(ImpactRecord(module="food", source_id=uuid.uuid4(), donor_user_id=uuid.UUID(user_id),
                        quantity=10, unit="plates", estimated_meals=10))
    db.commit()
    client.post(f"/api/v1/admin/users/{user_id}/delete", headers=admin, json={})

    # 31 days later: can't be restored, and the purge erases it.
    db.execute(update(User).where(User.email == "donor@example.org").values(deleted_at=utcnow() - timedelta(days=31)))
    db.commit()
    assert client.post(f"/api/v1/admin/users/{user_id}/restore", headers=admin).status_code == 410
    assert client.get("/api/v1/health/purge-deleted-accounts").json() == {"purged": 1}
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(User).where(User.email == "donor@example.org")) == 0
    assert db.scalar(select(func.count()).select_from(FoodDonation)) == 0
    # Impact totals survive, anonymously.
    assert db.scalar(select(ImpactRecord.donor_user_id)) is None
    assert client.get("/api/v1/health/purge-deleted-accounts").json() == {"purged": 0}
    # The email is free again.
    assert client.post("/api/v1/auth/register", json={"email": "donor@example.org", "password": PASSWORD, "full_name": "New"}).status_code == 201


def test_deleting_releases_google_link(client: TestClient, admin, db) -> None:  # type: ignore[no-untyped-def]
    make_user(client, "g@example.org", ["citizen"])
    user = db.scalar(select(User).where(User.email == "g@example.org"))
    db.add(OAuthAccount(user_id=user.id, provider="google", provider_subject="sub-1", email="g@example.org"))
    db.commit()
    client.post(f"/api/v1/admin/users/{user.id}/delete", headers=admin, json={})
    assert db.scalar(select(func.count()).select_from(OAuthAccount)) == 0
    db.expire_all()
    assert accounts.purge_date(db.get(User, user.id)) is not None
