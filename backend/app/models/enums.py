from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    CITIZEN = "citizen"
    FOOD_DONOR = "food_donor"
    NGO = "ngo"
    RECYCLER = "recycler"
    VOLUNTEER = "volunteer"
    ADMIN = "admin"

    @classmethod
    def self_assignable(cls) -> set[Role]:
        """Roles a user may pick during onboarding. ADMIN is granted only by
        another admin or the bootstrap CLI."""
        return {cls.CITIZEN, cls.FOOD_DONOR, cls.NGO, cls.RECYCLER, cls.VOLUNTEER}


def sql_in(values: type[StrEnum]) -> str:
    """Render an enum as a SQL ``IN (...)`` list for CHECK constraints."""
    return ", ".join(f"'{v.value}'" for v in values)
