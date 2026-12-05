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
    assert org["reviews"][0]["reviewer_name"] == "Asha" and org["reviews"][0]["item_title"]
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


# --- E-waste: citizen <-> recycler -------------------------------------------------------------
def completed_collection(client: TestClient, w) -> str:  # type: ignore[no-untyped-def]
    from datetime import UTC, datetime

    from tests.test_ewaste import matched

    rid = matched(client, w)
    rec = w["rec_a"]
    client.post(f"{API}/ewaste/requests/{rid}/accept", headers=rec)
    client.post(f"{API}/ewaste/requests/{rid}/schedule", headers=rec,
                json={"scheduled_for": (datetime.now(UTC) + timedelta(hours=5)).isoformat(), "collector_name": "Imran"})
    client.post(f"{API}/ewaste/requests/{rid}/picked-up", headers=rec)
    client.post(f"{API}/ewaste/requests/{rid}/received", headers=rec, json={"received_weight_kg": 4.6})
    for step in ("processing", "recycled", "complete"):
        assert client.post(f"{API}/ewaste/requests/{rid}/{step}", headers=rec).status_code == 200
    return rid


def test_citizen_and_recycler_review_each_other(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    from tests.test_ewaste import world as ewaste_world

    w = ewaste_world.__wrapped__(client, db)  # type: ignore[attr-defined]
    rid = completed_collection(client, w)

    state = client.get(f"{API}/ewaste/requests/{rid}/reviews", headers=w["citizen"]).json()
    assert state["your_role"] == "citizen" and state["can_review"] is True and state["subject_name"] == "GreenCircuit Recyclers"
    assert client.post(f"{API}/ewaste/requests/{rid}/reviews", json={"rating": 4, "comment": "Came on time"}, headers=w["citizen"]).status_code == 201
    assert client.post(f"{API}/ewaste/requests/{rid}/reviews", json={"rating": 5}, headers=w["citizen"]).json()["error"]["code"] == "already_reviewed"
    assert client.post(f"{API}/ewaste/requests/{rid}/reviews", json={"rating": 5}, headers=w["rec_a"]).status_code == 201
    # A recycler that wasn't part of it can't even see it.
    assert client.post(f"{API}/ewaste/requests/{rid}/reviews", json={"rating": 1}, headers=w["rec_b"]).status_code == 404

    both = client.get(f"{API}/ewaste/requests/{rid}/reviews", headers=w["rec_a"]).json()
    assert {r["reviewer_role"]: r["rating"] for r in both["reviews"]} == {"citizen": 4, "recycler": 5}
    assert all(r["context"] == "ewaste" for r in both["reviews"])

    detail = client.get(f"{API}/ewaste/requests/{rid}", headers=w["rec_a"]).json()
    assert detail["citizen_rating"] == {"average": 5.0, "count": 1}
    citizen_view = client.get(f"{API}/ewaste/requests/{rid}", headers=w["citizen"]).json()
    assert citizen_view["recycler_rating"] == {"average": 4.0, "count": 1} and citizen_view["citizen_id"] is None

    # Ratings are kept per context: the citizen has no food-donor rating.
    cid = detail["citizen_id"]
    assert client.get(f"{API}/reviews/users/{cid}?context=ewaste", headers=w["rec_b"]).json()["rating"]["count"] == 1
    assert client.get(f"{API}/reviews/users/{cid}?context=food", headers=w["rec_b"]).json()["rating"]["count"] == 0
    org = client.get(f"{API}/reviews/organizations/{citizen_view['recycler_id']}", headers=w["rec_b"]).json()
    assert org["reviews"][0]["item_title"].startswith("E-waste: ") and org["reviews"][0]["reviewer_name"] == "Asha"

    # The next citizen sees the recycler's rating when choosing.
    rid2 = __import__("tests.test_ewaste", fromlist=["new_request"]).new_request(client, w)
    matches = client.get(f"{API}/ewaste/requests/{rid2}/matches", headers=w["citizen"]).json()
    green = next(m for m in matches if m["name"] == "GreenCircuit Recyclers")
    assert green["rating"] == {"average": 4.0, "count": 1}


def test_ewaste_reviews_wait_for_completion(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    from tests.test_ewaste import matched
    from tests.test_ewaste import world as ewaste_world

    w = ewaste_world.__wrapped__(client, db)  # type: ignore[attr-defined]
    rid = matched(client, w)
    res = client.post(f"{API}/ewaste/requests/{rid}/reviews", json={"rating": 5}, headers=w["citizen"])
    assert res.status_code == 409 and res.json()["error"]["code"] == "review_not_open"


# --- History --------------------------------------------------------------------------------------
def test_history_names_everyone_involved(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    donation_id = completed_donation(client, world)

    donor = client.get(f"{API}/history", headers=world["donor"]).json()["items"]
    entry = next(e for e in donor if e["id"] == donation_id)
    assert entry["your_role"] == "donor" and entry["completed"] and entry["can_rate"] is True
    people = {p["label"]: p["name"] for p in entry["people"]}
    assert people["Received by"] == "Annapurna Food Bank" and people["Collected by"] == "Annapurna Food Bank team"
    assert entry["picked_up_at"] and entry["delivered_at"]

    ngo = client.get(f"{API}/history?kind=food", headers=world["ngo_a"]).json()["items"]
    assert [e["your_role"] for e in ngo] == ["ngo"] and {p["label"] for p in ngo[0]["people"]} >= {"Donated by", "Received by"}
    # Not involved: nothing.
    assert client.get(f"{API}/history", headers=world["ngo_b"]).json()["items"] == []

    # After rating, the entry says so.
    client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 5}, headers=world["donor"])
    again = next(e for e in client.get(f"{API}/history", headers=world["donor"]).json()["items"] if e["id"] == donation_id)
    assert again["reviewed"] is True and again["can_rate"] is False

    # The timeline says who did each step.
    timeline = client.get(f"{API}/food/donations/{donation_id}", headers=world["donor"]).json()["timeline"]
    by = {e["action"]: e["by"] for e in timeline}
    assert by["requested"] == "Annapurna Food Bank" and by["completed"] == "Annapurna Food Bank"


def test_history_for_ewaste(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    from tests.test_ewaste import world as ewaste_world

    w = ewaste_world.__wrapped__(client, db)  # type: ignore[attr-defined]
    rid = completed_collection(client, w)
    mine = client.get(f"{API}/history?kind=ewaste", headers=w["citizen"]).json()["items"]
    assert mine[0]["id"] == rid and mine[0]["your_role"] == "citizen"
    people = {p["label"]: p["name"] for p in mine[0]["people"]}
    assert people == {"Requested by": "Asha Rao", "Recycler": "GreenCircuit Recyclers", "Collected by": "Imran"}
    rec = client.get(f"{API}/history", headers=w["rec_a"]).json()["items"]
    assert rec[0]["your_role"] == "recycler" and "4.6 kg received" in rec[0]["subtitle"]


def test_admin_sees_platform_history_and_review_stats(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    from app.services import auth as auth_service

    donation_id = completed_donation(client, world)
    client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 2, "comment": "Late"}, headers=world["donor"])
    client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 5}, headers=world["ngo_a"])
    assert client.get(f"{API}/admin/history", headers=world["donor"]).status_code == 403
    auth_service.ensure_admin(db, "ngo-b@example.org", None)
    admin = world["ngo_b"]

    items = client.get(f"{API}/admin/history?completed=true", headers=admin).json()["items"]
    entry = next(e for e in items if e["id"] == donation_id)
    assert entry["your_role"] is None
    assert {p["label"]: p["name"] for p in entry["people"]}["Received by"] == "Annapurna Food Bank"
    assert sorted((r["by"], r["rating"]) for r in entry["ratings"]) == [("Donor", 2), ("NGO", 5)]
    assert client.get(f"{API}/admin/history?kind=ewaste", headers=admin).json()["items"] == []

    # One person's history, as the admin sees it.
    donor_id = client.get(f"{API}/auth/me", headers=world["donor"]).json()["id"]
    theirs = client.get(f"{API}/admin/users/{donor_id}/history", headers=admin).json()["items"]
    assert [e["your_role"] for e in theirs] == ["donor"]

    listed = client.get(f"{API}/admin/reviews?context=food", headers=admin).json()
    assert len(listed["items"]) == 2
    assert listed["stats"] == {"total": 2, "average": 3.5, "hidden": 0, "low": 1, "food": 2, "ewaste": 0}
    assert client.get(f"{API}/admin/reviews?context=ewaste", headers=admin).json()["items"] == []


def test_completion_asks_both_sides_to_rate_and_notifications_filter_by_category(client: TestClient, world, db) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    from tests.test_ewaste import world as ewaste_world

    donation_id = completed_donation(client, world)
    donor_reviews = client.get(f"{API}/notifications?category=reviews", headers=world["donor"]).json()["items"]
    assert [(n["kind"], n["link"]) for n in donor_reviews] == [("review.request", f"/food/donations/{donation_id}#reviews")]
    assert donor_reviews[0]["title"].startswith("Rate Annapurna Food Bank")
    ngo_reviews = client.get(f"{API}/notifications?category=reviews", headers=world["ngo_a"]).json()["items"]
    assert ngo_reviews[0]["kind"] == "review.request" and "donor" in ngo_reviews[0]["title"]

    activity = client.get(f"{API}/notifications?category=activity", headers=world["donor"]).json()["items"]
    assert activity and all(n["kind"].startswith(("food.", "ewaste.")) for n in activity)
    account = client.get(f"{API}/notifications?category=account", headers=world["donor"]).json()["items"]
    assert all(not n["kind"].startswith(("food.", "ewaste.", "review.")) for n in account)

    # Getting a review links straight to the reviews section.
    client.post(f"{API}/food/donations/{donation_id}/reviews", json={"rating": 5}, headers=world["donor"])
    got = client.get(f"{API}/notifications?category=reviews", headers=world["ngo_a"]).json()["items"]
    assert got[0]["kind"] == "review.received" and got[0]["link"].endswith("#reviews")

    w = ewaste_world.__wrapped__(client, db)  # type: ignore[attr-defined]
    rid = completed_collection(client, w)
    for who in ("citizen", "rec_a"):
        kinds = [(n["kind"], n["link"]) for n in client.get(f"{API}/notifications?category=reviews", headers=w[who]).json()["items"]]
        assert ("review.request", f"/ewaste/requests/{rid}#reviews") in kinds
