"""The demonstration seed loads a consistent dataset and resets cleanly."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import seed
from app.models.food import FoodDonation, ImpactRecord
from app.models.identity import User


def test_seed_load_and_reset(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    real = client.post("/api/v1/auth/register", json={"email": "real@example.org", "password": "green-planet-42", "full_name": "Real"})
    assert real.status_code == 201

    created = seed.load("demo-pass-123")
    assert created == {"users": 25, "donations": 10, "ewaste_requests": 10}
    with pytest.raises(SystemExit):
        seed.load("demo-pass-123")  # refuses to double-load

    # Demo accounts work and the platform figures come from the seeded records.
    login = client.post("/api/v1/auth/login", json={"email": "demo.donor1@example.org", "password": "demo-pass-123"})
    assert login.status_code == 200 and login.json()["user"]["profile"]["full_name"].startswith("Demo")
    food = client.get("/api/v1/analytics/food/summary").json()
    assert food["completed_donations"] == 3 and food["estimated_meals"] == 120  # 120 plates; items/kg aren't converted
    ew = client.get("/api/v1/analytics/ewaste/summary").json()
    assert ew["completed_collections"] == 3 and ew["recycled_weight_kg"] > 0
    statuses = dict(db.execute(select(FoodDonation.status, func.count()).group_by(FoodDonation.status)).all())
    assert statuses == {"available": 3, "requested": 1, "accepted": 1, "pickup_assigned": 1, "picked_up": 1, "completed": 3}
    assert all(t.endswith("(demo)") for t in db.scalars(select(FoodDonation.title)))

    removed = seed.reset()
    assert removed == {"users": 25, "donations": 10, "ewaste_requests": 10}
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(User)) == 1  # the real account is untouched
    assert db.scalar(select(func.count()).select_from(ImpactRecord)) == 0
    assert seed.reset() == {"users": 0}
