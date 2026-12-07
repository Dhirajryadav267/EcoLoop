"""Phone, name and PIN-code checks shared by profile, onboarding and pickups."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.profile import ProfileUpdate
from app.schemas.validators import phone_error
from tests.test_food import world  # noqa: F401 - fixture


@pytest.mark.parametrize("ok", ["98765 43210", "+91 98765 43210", "+91 20 5555 0101", "020-5555-0101", "+1 (415) 555-0100"])
def test_valid_phone_numbers(ok: str) -> None:
    assert phone_error(ok) is None


@pytest.mark.parametrize("bad", ["12345", "98765432101234567", "5876543210", "+91 98765", "+91 98765 432101", "abc", "+12"])
def test_invalid_phone_numbers(bad: str) -> None:
    assert phone_error(bad) is not None


def test_profile_rejects_bad_phone_name_and_pin() -> None:
    for body in ({"phone": "123"}, {"full_name": "12345"}, {"postal_code": "4110"}, {"postal_code": "011001"}):
        with pytest.raises(ValidationError):
            ProfileUpdate(**body)
    ok = ProfileUpdate(phone="98765 43210", full_name="Asha Rao", postal_code="411001")
    assert ok.phone == "98765 43210" and ok.postal_code == "411001"


def test_api_returns_a_clear_message(client, world) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    res = client.patch("/api/v1/profiles/me", json={"phone": "9999"}, headers=world["donor"])
    assert res.status_code == 422 and "phone" in res.text.lower()
    assert client.patch("/api/v1/profiles/me", json={"phone": "+91 98765 43210"}, headers=world["donor"]).status_code == 200
