"""Fixed option lists used during onboarding and in organization profiles.

These are the single source of truth: the API validates against them and the
frontend reads them from ``GET /api/v1/meta/options``. (Food and e-waste
categories move into admin-managed tables when listings arrive in Phases 3–4;
the slugs here will be kept as their keys.)
"""

from __future__ import annotations

from enum import StrEnum


class OrganizationKind(StrEnum):
    NGO = "ngo"
    RECYCLER = "recycler"
    FOOD_BUSINESS = "food_business"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class DonorType(StrEnum):
    INDIVIDUAL = "individual"
    RESTAURANT = "restaurant"
    HOTEL = "hotel"
    SUPERMARKET = "supermarket"
    CATERER = "caterer"
    EVENT = "event"
    OTHER_BUSINESS = "other_business"


class FoodCategory(StrEnum):
    COOKED_MEALS = "cooked_meals"
    BAKERY = "bakery"
    FRUITS_VEGETABLES = "fruits_vegetables"
    DAIRY = "dairy"
    PACKAGED_FOOD = "packaged_food"
    GRAINS_STAPLES = "grains_staples"
    BEVERAGES = "beverages"
    OTHER = "other"


class EwasteCategory(StrEnum):
    MOBILE_PHONES = "mobile_phones"
    TABLETS = "tablets"
    LAPTOPS = "laptops"
    DESKTOP_COMPUTERS = "desktop_computers"
    MONITORS = "monitors"
    KEYBOARDS = "keyboards"
    MICE = "mice"
    CHARGERS_ADAPTERS = "chargers_adapters"
    BATTERIES = "batteries"
    CIRCUIT_BOARDS = "circuit_boards"
    PRINTERS = "printers"
    TELEVISIONS = "televisions"
    OTHER_COMPONENTS = "other_components"


class VehicleType(StrEnum):
    NONE = "none"
    BICYCLE = "bicycle"
    TWO_WHEELER = "two_wheeler"
    CAR = "car"
    VAN = "van"


class Weekday(StrEnum):
    MON = "mon"
    TUE = "tue"
    WED = "wed"
    THU = "thu"
    FRI = "fri"
    SAT = "sat"
    SUN = "sun"


LABELS: dict[str, dict[str, str]] = {
    "donor_types": {
        "individual": "Individual / household",
        "restaurant": "Restaurant",
        "hotel": "Hotel",
        "supermarket": "Supermarket / grocery",
        "caterer": "Caterer",
        "event": "Event / venue",
        "other_business": "Other business",
    },
    "food_categories": {
        "cooked_meals": "Cooked meals",
        "bakery": "Bakery",
        "fruits_vegetables": "Fruits & vegetables",
        "dairy": "Dairy",
        "packaged_food": "Packaged food",
        "grains_staples": "Grains & staples",
        "beverages": "Beverages",
        "other": "Other",
    },
    "ewaste_categories": {
        "mobile_phones": "Mobile phones",
        "tablets": "Tablets",
        "laptops": "Laptops",
        "desktop_computers": "Desktop computers",
        "monitors": "Monitors",
        "keyboards": "Keyboards",
        "mice": "Mice",
        "chargers_adapters": "Chargers & adapters",
        "batteries": "Batteries",
        "circuit_boards": "Circuit boards",
        "printers": "Printers",
        "televisions": "Televisions",
        "other_components": "Other electronic components",
    },
    "vehicle_types": {
        "none": "No vehicle (on foot / public transport)",
        "bicycle": "Bicycle",
        "two_wheeler": "Motorbike / scooter",
        "car": "Car",
        "van": "Van / small truck",
    },
    "weekdays": {"mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat", "sun": "Sun"},
}
