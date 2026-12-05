"""Ratings and reviews between donors and NGOs."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.security import utcnow
from app.models.food import FoodDonation
from tests.test_food import accepted_donation, world  # noqa: F401 - fixture

API = "/api/v1"


def completed_donation(client: TestClient, world) -> str:  # type: ignore[no-untyped-def]  # noqa: F811
    donation_id = accepted_donation(client, world)
    ngo = world["ngo_a"]
    client.post(f"{API}/food/donations/{donation_id}/pickup", json={}, headers=ngo)
    for step in ("picked-up", "delivered", "complete"):
        res = client.post(f"{API}/food/donations/{donation_id}/{step}", headers=ngo)
        assert res.status_code == 200, res.text
    return donation_id


def test_reviews_open_only_after_completion(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    donation_id = accepted_donation(client, world)
    state = client.get(f"{API}/food/donations/{donation_id}/reviews", headers=world["donor"]).json()
    assert state["your_role"] == "donor" and state["can_review"] is False and "completed" in state["reason"]
    res = client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 5}, headers=world["donor"])
    assert res.status_code == 409 and res.json()["error"]["code"] == "review_not_open"


def test_both_sides_review_once_and_ratings_show_up(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    donation_id = completed_donation(client, world)

    state = client.get(f"{API}/food/donations/{donation_id}/reviews", headers=world["donor"]).json()
    assert state["can_review"] is True and state["subject_name"] == "Annapurna Food Bank"
    mine = client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 5, "comment": "  On time, very kind.  "},
                       headers=world["donor"])
    assert mine.status_code == 201 and mine.json()["comment"] == "On time, very kind." and mine.json()["mine"] is True
    again = client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 1}, headers=world["donor"])
    assert again.json()["error"]["code"] == "already_reviewed"

    assert client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 4}, headers=world["ngo_a"]).status_code == 201
    # Someone who wasn't part of it can't review.
    other = client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 1}, headers=world["ngo_b"])
    assert other.status_code in (403, 404)
    assert client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 6}, headers=world["donor"]).status_code == 422

    both = client.get(f"{API}/food/donations/{donation_id}/reviews", headers=world["ngo_a"]).json()
    assert {r["reviewer_role"]: r["rating"] for r in both["reviews"]} == {"donor": 5, "ngo": 4}
    assert both["can_review"] is False

    # Summaries: the NGO (organization) and the donor (user).
    detail = client.get(f"{API}/food/donations/{donation_id}", headers=world["donor"]).json()
    ngo_id = detail["requests"][0]["ngo_id"]
    assert detail["requests"][0]["ngo_rating"] == {"average": 5.0, "count": 1}
    assert detail["donor_rating"] == {"average": 4.0, "count": 1}
    org = client.get(f"{API}/reviews/organizations/{ngo_id}", headers=world["ngo_b"]).json()
    assert org["rating"] == {"average": 5.0, "count": 1} and org["distribution"]["5"] == 1
    assert org["reviews"][0]["reviewer_name"] == "Asha" and org["reviews"][0]["donation_title"]
    donor = client.get(f"{API}/reviews/users/{detail['donor_id']}", headers=world["ngo_b"]).json()
    assert donor["rating"]["average"] == 4.0 and donor["reviews"][0]["reviewer_name"] == "Annapurna Food Bank"

    # The feed shows the NGO's rating on its map/list entry.
    feed = client.get(f"{API}/feed/nearby?kinds=partners", headers=world["donor"]).json()["items"]
    annapurna = next(i for i in feed if i["title"] == "Annapurna Food Bank")
    assert annapurna["rating"] == 5.0 and annapurna["rating_count"] == 1

    # The NGO got an in-app notification.
    notes = client.get(f"{API}/notifications", headers=world["ngo_a"]).json()["items"]
    assert any(n["kind"] == "review.received" for n in notes)


def test_review_window_closes(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    donation_id = completed_donation(client, world)
    db.execute(update(FoodDonation).values(completed_at=utcnow() - timedelta(days=61)))
    db.commit()
    res = client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 3}, headers=world["donor"])
    assert res.status_code == 409 and res.json()["error"]["code"] == "review_not_open"


def test_admin_can_hide_a_review(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    from app.services import auth as auth_service

    donation_id = completed_donation(client, world)
    client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 1, "comment": "rude words"}, headers=world["donor"])
    auth_service.ensure_admin(db, "ngo-b@example.org", None)
    admin = world["ngo_b"]
    assert client.get(f"{API}/admin/reviews", headers=world["donor"]).status_code == 403
    listed = client.get(f"{API}/admin/reviews?max_rating=2", headers=admin).json()["items"]
    assert len(listed) == 1 and listed[0]["subject_name"] == "Annapurna Food Bank"
    hidden = client.post(f"{API}/admin/reviews/{listed[0]['id']}/visibility", json={"hidden": True, "reason": "Abusive"}, headers=admin).json()
    assert hidden["hidden_at"] and hidden["hidden_reason"] == "Abusive"

    detail = client.get(f"{API}/food/donations/{donation_id}", headers=world["donor"]).json()
    org = client.get(f"{API}/reviews/organizations/{detail['requests'][0]['ngo_id']}", headers=world["donor"]).json()
    assert org["rating"] == {"average": None, "count": 0} and org["reviews"] == []
