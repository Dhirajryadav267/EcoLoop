"""Demonstration data (fictional people and organizations).

    python -m app.seed load     # requires DEMO_PASSWORD (min 8 chars) in the environment
    python -m app.seed reset    # removes every demo record

Everything created here is clearly labelled: emails are demo.*@example.org,
names start with "Demo", organization descriptions say "Demonstration data",
and donation titles end with "(demo)". ``reset`` deletes only those records.
Running ``load`` twice is refused until ``reset`` has been run.

Run it against a database you're happy to fill with sample data. It is never
run automatically, and in particular not against production by CI.
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, or_, select

from app.core.security import hash_password, utcnow
from app.db.session import _session_factory
from app.models.auth_support import EmailVerificationToken
from app.models.enums import Role
from app.models.ewaste import EwasteItem, EwastePickup, EwasteRequest
from app.models.food import FoodDonation, FoodPickup, FoodRequest, ImpactRecord
from app.models.identity import Profile, User, UserRole
from app.models.notification import Notification
from app.models.organization import Organization, VolunteerProfile
from app.models.system import AuditLog

DOMAIN = "example.org"
PREFIX = "demo."
BASE = (18.5204, 73.8567)  # Pune; points are spread around it

PLACES = [
    ("Shivaji Nagar", 0.012, -0.011), ("Koregaon Park", 0.016, 0.035), ("Kothrud", -0.012, -0.050),
    ("Viman Nagar", 0.047, 0.060), ("Hadapsar", -0.024, 0.080), ("Aundh", 0.040, -0.040),
    ("Baner", 0.040, -0.070), ("Camp", -0.004, 0.022), ("Deccan", 0.002, -0.015), ("Wakad", 0.075, -0.090),
]


def _loc(i: int) -> dict:
    area, dlat, dlon = PLACES[i % len(PLACES)]
    return {"address_line": f"{10 + i} Demo Street, {area}", "city": "Pune", "region": "Maharashtra",
            "postal_code": "4110" + f"{i % 60:02d}", "country": "IN",
            "latitude": round(BASE[0] + dlat, 5), "longitude": round(BASE[1] + dlon, 5)}


def _user(db, key: str, name: str, roles: list[Role], i: int, pw_hash: str) -> User:  # type: ignore[no-untyped-def]
    u = User(email=f"{PREFIX}{key}@{DOMAIN}", password_hash=pw_hash, email_verified=True, onboarding_completed=True)
    loc = _loc(i)
    u.profile = Profile(full_name=f"Demo {name}", phone=f"+91 90000 {10000 + i:05d}", **loc)
    for r in roles:
        u.roles.append(UserRole(role=r.value))
    db.add(u)
    db.flush()
    return u


def _org(owner: User, kind: str, name: str, i: int, **extra) -> Organization:  # type: ignore[no-untyped-def]
    org = Organization(owner_user_id=owner.id, kind=kind, name=f"Demo {name}", verification_status="verified",
                       verified_at=utcnow(), description="Demonstration data, not a real organization.",
                       registration_number=f"DEMO-{kind[:3].upper()}-{100 + i}", **_loc(i), **extra)
    owner.organizations.append(org)
    return org


def _audit(db, action: str, entity_type: str, entity_id: uuid.UUID, actor: uuid.UUID | None, at) -> None:  # type: ignore[no-untyped-def]
    db.add(AuditLog(actor_user_id=actor, action=action, entity_type=entity_type, entity_id=str(entity_id), created_at=at))


def load(password: str) -> dict[str, int]:
    pw = hash_password(password)
    now = utcnow()
    with _session_factory()() as db:
        if db.scalar(select(func.count()).select_from(User).where(User.email.like(f"{PREFIX}%@{DOMAIN}"))):
            raise SystemExit("Demo data already exists. Run `python -m app.seed reset` first.")

        donors_spec = [("restaurant", "Spice Route Kitchen"), ("hotel", "Riverside Hotel"), ("supermarket", "FreshMart"),
                       ("caterer", "Feast Caterers"), ("individual", None)]
        donors = []
        for i, (kind, biz) in enumerate(donors_spec):
            u = _user(db, f"donor{i + 1}", biz or "Home Cook", [Role.FOOD_DONOR], i, pw)
            if biz:
                _org(u, "food_business", biz, i, business_type=kind)
            donors.append(u)

        ngo_cats = [["cooked_meals", "bakery"], ["cooked_meals", "fruits_vegetables", "dairy"], ["packaged_food", "grains_staples"],
                    ["cooked_meals", "bakery", "packaged_food"], ["fruits_vegetables", "dairy", "beverages"]]
        ngos = []
        for i, name in enumerate(["Annapurna Food Bank", "Second Helping", "Roti Ghar Trust", "Hope Kitchen", "Fresh Start Foundation"]):
            u = _user(db, f"ngo{i + 1}", f"{name} coordinator", [Role.NGO], i + 2, pw)
            ngos.append(_org(u, "ngo", name, i + 2, service_radius_km=12, daily_meal_capacity=100 + 60 * i,
                             accepted_food_categories=ngo_cats[i]))

        rec_cats = [["mobile_phones", "tablets", "laptops", "chargers_adapters", "batteries"],
                    ["desktop_computers", "monitors", "keyboards", "mice", "printers"],
                    ["televisions", "monitors", "circuit_boards", "other_components"],
                    ["mobile_phones", "chargers_adapters", "batteries", "circuit_boards"],
                    ["laptops", "desktop_computers", "printers", "keyboards", "mice", "tablets"]]
        recyclers = []
        for i, name in enumerate(["GreenCircuit Recyclers", "ByteBack E-Waste", "ReNew Electronics", "CellCycle", "Clean Compute"]):
            u = _user(db, f"recycler{i + 1}", f"{name} manager", [Role.RECYCLER], i + 4, pw)
            recyclers.append(_org(u, "recycler", name, i + 4, service_radius_km=30, monthly_capacity_kg=2000 + 500 * i,
                                  accepted_ewaste_categories=rec_cats[i]))

        volunteers = []
        for i in range(5):
            u = _user(db, f"volunteer{i + 1}", f"Volunteer {i + 1}", [Role.VOLUNTEER], i + 6, pw)
            u.volunteer_profile = VolunteerProfile(user_id=u.id, vehicle_type=["two_wheeler", "bicycle", "car", "two_wheeler", "van"][i],
                                                   availability_days=["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                                                   service_radius_km=10)
            volunteers.append(u)
        citizens = [_user(db, f"citizen{i + 1}", f"Citizen {i + 1}", [Role.CITIZEN], i + 1, pw) for i in range(5)]
        db.flush()

        # --- 10 donations across the lifecycle ---------------------------------------------------
        food_plan = [
            ("Veg biryani from lunch buffet", "cooked_meals", "veg", 40, "plates", "available"),
            ("Assorted bread and buns", "bakery", "vegan", 25, "items", "available"),
            ("Fruit crates (bananas, apples)", "fruits_vegetables", "vegan", 18, "kg", "available"),
            ("Dal and rice meals", "cooked_meals", "veg", 60, "portions", "requested"),
            ("Packaged snack boxes", "packaged_food", "veg", 50, "boxes", "accepted"),
            ("Paneer curry and rotis", "cooked_meals", "veg", 35, "plates", "pickup_assigned"),
            ("Milk packets", "dairy", "veg", 30, "packets", "picked_up"),
            ("Wedding reception surplus", "cooked_meals", "non_veg", 120, "plates", "completed"),
            ("Bakery end-of-day items", "bakery", "veg", 40, "items", "completed"),
            ("Rice and lentil sacks", "grains_staples", "vegan", 25, "kg", "completed"),
        ]
        donation_count = 0
        for i, (title, cat, diet, qty, unit, status) in enumerate(food_plan):
            donor = donors[i % 5]
            prepared = now - timedelta(hours=2 + i) if status != "completed" else now - timedelta(days=3 + i)
            deadline = prepared + timedelta(hours=8)
            biz = next((o for o in donor.organizations), None)
            d = FoodDonation(donor_user_id=donor.id, organization_id=biz.id if biz else None, title=f"{title} (demo)",
                             description="Demonstration listing.", category_slug=cat, diet=diet, quantity=qty, quantity_unit=unit,
                             prepared_at=prepared, storage_method="room_temperature" if cat != "dairy" else "refrigerated",
                             pickup_deadline=deadline, status=status, published_at=prepared + timedelta(minutes=10),
                             pickup_notes="Demo pickup instructions.", **_loc(i))
            db.add(d)
            db.flush()
            _audit(db, "food.created", "food_donation", d.id, donor.id, prepared)
            _audit(db, "food.published", "food_donation", d.id, donor.id, prepared + timedelta(minutes=10))
            ngo = next((n for n in ngos if cat in (n.accepted_food_categories or [])), ngos[0])
            if status in ("requested", "accepted", "pickup_assigned", "picked_up", "completed"):
                req = FoodRequest(donation_id=d.id, ngo_organization_id=ngo.id, requested_by_user_id=ngo.owner_user_id,
                                  message="We can collect today.", status="pending" if status == "requested" else "accepted",
                                  created_at=prepared + timedelta(minutes=30))
                db.add(req)
                db.flush()
                _audit(db, "food.requested", "food_donation", d.id, ngo.owner_user_id, req.created_at)
                if status != "requested":
                    req.decided_at = prepared + timedelta(minutes=45)
                    _audit(db, "food.request_accepted", "food_donation", d.id, donor.id, req.decided_at)
                if status in ("pickup_assigned", "picked_up", "completed"):
                    vol = volunteers[i % 5]
                    pickup = FoodPickup(donation_id=d.id, request_id=req.id, assignee_user_id=vol.id,
                                        assigned_by_user_id=ngo.owner_user_id, assigned_at=prepared + timedelta(hours=1))
                    db.add(pickup)
                    _audit(db, "food.pickup_assigned", "food_donation", d.id, ngo.owner_user_id, pickup.assigned_at)
                    if status in ("picked_up", "completed"):
                        pickup.picked_up_at = prepared + timedelta(hours=2)
                        _audit(db, "food.picked_up", "food_donation", d.id, vol.id, pickup.picked_up_at)
                    if status == "completed":
                        pickup.delivered_at = prepared + timedelta(hours=3)
                        d.completed_at = prepared + timedelta(hours=4)
                        _audit(db, "food.delivered", "food_donation", d.id, vol.id, pickup.delivered_at)
                        _audit(db, "food.completed", "food_donation", d.id, ngo.owner_user_id, d.completed_at)
                        db.add(ImpactRecord(module="food", source_id=d.id, donor_user_id=donor.id, organization_id=ngo.id,
                                            category_slug=cat, quantity=qty, unit=unit,
                                            estimated_meals=qty if unit in ("plates", "portions") else None,
                                            weight_kg=qty if unit == "kg" else None, completed_at=d.completed_at))
            donation_count += 1

        # --- 10 e-waste requests across the lifecycle ---------------------------------------------------
        ew_plan = [
            ([("mobile_phones", 2, 0.2), ("chargers_adapters", 3, 0.15)], "user_confirmed"),
            ([("laptops", 1, 2.2)], "user_confirmed"),
            ([("monitors", 1, 4.5), ("keyboards", 2, 0.8)], "matched"),
            ([("batteries", 6, 0.05)], "matched"),
            ([("printers", 1, 7.0)], "accepted"),
            ([("televisions", 1, 9.0)], "pickup_scheduled"),
            ([("tablets", 2, 0.5), ("mobile_phones", 1, 0.2)], "processing"),
            ([("desktop_computers", 1, 8.0), ("mice", 2, 0.1)], "completed"),
            ([("laptops", 2, 2.0), ("chargers_adapters", 2, 0.3)], "completed"),
            ([("circuit_boards", 4, 0.3)], "completed"),
        ]
        ew_count = 0
        for i, (items, status) in enumerate(ew_plan):
            citizen = citizens[i % 5]
            created = now - timedelta(days=1 + i)
            cats = {c for c, _, _ in items}
            rec = next((r for r in recyclers if cats <= set(r.accepted_ewaste_categories or [])), None)
            r = EwasteRequest(citizen_user_id=citizen.id, status=status, preferred_from=now + timedelta(hours=4),
                              preferred_to=now + timedelta(days=3), notes="Demonstration request.", created_at=created, **_loc(i + 3))
            for pos, (cat, qty, wt) in enumerate(items):
                r.items.append(EwasteItem(position=pos, confirmed_category=cat, quantity=qty, approx_weight_kg=wt, condition="not_working",
                                          description="Demo item"))
            db.add(r)
            db.flush()
            _audit(db, "ewaste.requested", "ewaste_request", r.id, citizen.id, created)
            _audit(db, "ewaste.user_confirmed", "ewaste_request", r.id, citizen.id, created)
            if status not in ("user_confirmed",) and rec is not None:
                r.recycler_organization_id, r.matched_at = rec.id, created + timedelta(hours=1)
                _audit(db, "ewaste.matched", "ewaste_request", r.id, citizen.id, r.matched_at)
            if status in ("accepted", "pickup_scheduled", "processing", "completed") and rec is not None:
                r.accepted_at = created + timedelta(hours=3)
                _audit(db, "ewaste.accepted", "ewaste_request", r.id, rec.owner_user_id, r.accepted_at)
            if status in ("pickup_scheduled", "processing", "completed") and rec is not None:
                r.pickup = EwastePickup(request_id=r.id, scheduled_for=created + timedelta(days=1), collector_name="Demo Collector",
                                        collector_phone="+91 90000 99999")
                _audit(db, "ewaste.pickup_scheduled", "ewaste_request", r.id, rec.owner_user_id, created + timedelta(hours=4))
            if status in ("processing", "completed") and rec is not None:
                r.pickup.picked_up_at = created + timedelta(days=1)  # type: ignore[union-attr]
                r.received_weight_kg = round(sum(q * w for _, q, w in items), 2)
                _audit(db, "ewaste.picked_up", "ewaste_request", r.id, rec.owner_user_id, created + timedelta(days=1))
                _audit(db, "ewaste.received", "ewaste_request", r.id, rec.owner_user_id, created + timedelta(days=1, hours=2))
                _audit(db, "ewaste.processing", "ewaste_request", r.id, rec.owner_user_id, created + timedelta(days=1, hours=3))
            if status == "completed" and rec is not None:
                r.completed_at = created + timedelta(days=2)
                _audit(db, "ewaste.recycled", "ewaste_request", r.id, rec.owner_user_id, created + timedelta(days=2))
                _audit(db, "ewaste.completed", "ewaste_request", r.id, rec.owner_user_id, r.completed_at)
                db.add(ImpactRecord(module="ewaste", source_id=r.id, donor_user_id=citizen.id, organization_id=rec.id,
                                    quantity=sum(q for _, q, _ in items), unit="items", weight_kg=r.received_weight_kg,
                                    completed_at=r.completed_at))
            ew_count += 1

        db.commit()
        users = db.scalar(select(func.count()).select_from(User).where(User.email.like(f"{PREFIX}%@{DOMAIN}"))) or 0
        return {"users": int(users), "donations": donation_count, "ewaste_requests": ew_count}


def reset() -> dict[str, int]:
    with _session_factory()() as db:
        ids = list(db.scalars(select(User.id).where(User.email.like(f"{PREFIX}%@{DOMAIN}"))))
        if not ids:
            return {"users": 0}
        donation_ids = list(db.scalars(select(FoodDonation.id).where(FoodDonation.donor_user_id.in_(ids))))
        ew_ids = list(db.scalars(select(EwasteRequest.id).where(EwasteRequest.citizen_user_id.in_(ids))))
        org_ids = list(db.scalars(select(Organization.id).where(Organization.owner_user_id.in_(ids))))
        source_ids = [str(i) for i in donation_ids + ew_ids]
        db.execute(delete(ImpactRecord).where(or_(ImpactRecord.source_id.in_(donation_ids + ew_ids),
                                                  ImpactRecord.donor_user_id.in_(ids), ImpactRecord.organization_id.in_(org_ids))))
        db.execute(delete(AuditLog).where(or_(AuditLog.actor_user_id.in_(ids), AuditLog.entity_id.in_(source_ids))))
        # Real users' requests for demo donations, and demo collections assigned to real recyclers, go too.
        db.execute(delete(FoodRequest).where(or_(FoodRequest.donation_id.in_(donation_ids), FoodRequest.ngo_organization_id.in_(org_ids))))
        db.execute(delete(Notification).where(Notification.user_id.in_(ids)))
        db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.user_id.in_(ids)))
        db.execute(delete(User).where(User.id.in_(ids)))  # cascades to profiles, roles, orgs, donations, requests, pickups
        db.commit()
        return {"users": len(ids), "donations": len(donation_ids), "ewaste_requests": len(ew_ids)}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("load", "reset"):
        print(__doc__)
        return 2
    if argv[1] == "reset":
        print("Removed:", reset())
        return 0
    password = os.environ.get("DEMO_PASSWORD", "")
    if len(password) < 8:
        print("Set DEMO_PASSWORD (at least 8 characters). Demo accounts sign in with it.")
        return 2
    print("Created:", load(password))
    print(f"Sign in as e.g. {PREFIX}donor1@{DOMAIN}, {PREFIX}ngo1@{DOMAIN}, {PREFIX}recycler1@{DOMAIN}, "
          f"{PREFIX}volunteer1@{DOMAIN}, {PREFIX}citizen1@{DOMAIN} with DEMO_PASSWORD.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
