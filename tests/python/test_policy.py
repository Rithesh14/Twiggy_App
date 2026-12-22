import math
from typing import Any

import pytest

from apps.api.commerce.cart import Snapshot, review
from apps.api.commerce.policy import Restrictions, distance, food_blocker, limits, open_at
from apps.api.commerce.wire import Denial, validate


@pytest.mark.parametrize(
    "diet,eligible",
    [
        ("jain", [True, False, False, False]),
        ("veg", [True, True, False, False]),
        ("eggetarian", [True, True, True, False]),
        ("nonveg", [True, True, True, True]),
    ],
)
def test_food_matrix(diet: str, eligible: list[bool]):
    foods: list[tuple[str, bool, list[str]]] = [
        ("veg", True, []),
        ("veg", False, []),
        ("egg", False, ["egg"]),
        ("nonveg", False, []),
    ]
    rules = Restrictions(diet, [], 50000, None)
    for (kind, jain, tags), allowed in zip(foods, eligible, strict=True):
        assert (
            food_blocker({"veg_type": kind, "jain_friendly": jain, "allergens": tags}, rules)
            is None
        ) == allowed


@pytest.mark.parametrize(
    "item",
    [
        {"veg_type": "veg", "jain_friendly": False},
        {"veg_type": "veg", "jain_friendly": False, "allergens": ["new"]},
        {"veg_type": "egg", "jain_friendly": False, "allergens": []},
        {"veg_type": "veg", "jain_friendly": False, "allergens": ["egg"]},
        {"veg_type": "nonveg", "jain_friendly": True, "allergens": []},
    ],
)
def test_inconsistent_food_metadata(item: dict[str, Any]):
    assert food_blocker(item, Restrictions("nonveg", [], 50000, None)) == "SAFETY_UNKNOWN"


def test_hours_every_minute():
    for minute in range(1440):
        assert open_at({"is_open": True, "open_hours": "10:00-23:00"}, minute) == (
            600 <= minute < 1380
        )
        assert open_at({"is_open": True, "open_hours": "18:00-02:00"}, minute) == (
            minute >= 1080 or minute < 120
        )
        assert not open_at({"is_open": False, "open_hours": "18:00-02:00"}, minute)
    with pytest.raises(Denial, match="BAD_CLOCK"):
        open_at({"is_open": True, "open_hours": "18:00-02:00"}, 1440)


def test_effective_constraints_intersect():
    active = limits(
        {"diet": "veg", "budget_paise": 90000, "allergens": ["soy"]},
        {"diet": "jain", "cap_paise": 50000, "excluded": ["peanut"], "eta_limit": 40},
        {
            "diet": "nonveg",
            "max_total": 500,
            "strict_under": True,
            "exclude_allergens": ["dairy"],
            "max_eta_minutes": 50,
        },
    )
    assert active == Restrictions("jain", ["dairy", "peanut", "soy"], 49999, 40)


def test_round_travel_up_and_prepare_in_parallel():
    profile = {"latitude": 0, "longitude": 0, "city": "Pune"}
    vendor = {
        "latitude": math.degrees(2.39 / 6371),
        "longitude": 0,
        "city": "Pune",
        "is_open": True,
        "open_hours": "10:00-23:00",
    }
    dishes: dict[str, dict[str, Any]] = {
        key: {
            "id": key,
            "restaurant_id": "R001",
            "name": "Item",
            "veg_type": "veg",
            "jain_friendly": True,
            "allergens": [],
            "price_paise": 12345,
            "spice_level": 3,
            "prep_minutes": prep,
        }
        for key, prep in [("D0001", 12), ("D0002", 22)]
    }
    lines = [{"dish_id": key, "min_spice": 1, "max_spice": 4, "quantity": 2} for key in dishes]
    s = Snapshot({"cart_id": "local", "revision": 2}, profile, lines, dishes, {"R001": vendor})
    cart = review(s, s.lines, Restrictions("veg", [], 49380, 30))
    assert cart["total"] == 493.8 and cart["eta_minutes"] == 30 and not cart["blockers"]
    vendor["latitude"] = math.degrees(2.41 / 6371)
    assert review(s, s.lines, Restrictions("veg", [], 49379, 30))["blockers"] == [
        "BUDGET_EXCEEDED",
        "ETA_EXCEEDED",
    ]
    with pytest.raises(Denial, match="NO_LOCATION"):
        distance({}, profile)


@pytest.mark.parametrize(
    "extra",
    [
        {"operation": "remove", "quantity": 1},
        {"operation": "swap", "replace_dish_id": "D0001"},
        {"operation": "set"},
        {"quantity": 100},
        {"quantity": 0},
        {"quantity": False},
        {"unit_price": 1},
        {"constraints": {"strict_under": False}},
        {"constraints": {"max_total": 1.001}},
        {"constraints": {"exclude_allergens": ["unknown"]}},
        {"constraints": {"max_spice_level": 6}},
    ],
)
def test_strict_edit_schema(extra: dict[str, Any]):
    with pytest.raises(Denial, match="INVALID_REQUEST"):
        validate("add_to_cart", {"dish_id": "D0001", **extra})


def test_integer_valued_sdk_numbers_can_be_added():
    # JSON-RPC decodes 1.0 as a float. It is a JSON Schema integer, as in the REST adapter.
    from apps.api.commerce.cart import propose

    p: dict[str, Any] = {
        "diet": "veg",
        "allergens": [],
        "budget_paise": 20000,
        "city": "Pune",
        "latitude": 18,
        "longitude": 73,
    }
    r = {
        "city": "Pune",
        "latitude": 18,
        "longitude": 73,
        "is_open": True,
        "open_hours": "10:00-23:00",
    }
    d: dict[str, Any] = {
        "id": "D0001",
        "restaurant_id": "R001",
        "name": "Rice",
        "veg_type": "veg",
        "jain_friendly": True,
        "allergens": [],
        "spice_level": 0,
        "price_paise": 12345,
        "prep_minutes": 15,
    }
    s = Snapshot({"cart_id": "local", "revision": 0}, p, [], {"D0001": d}, {"R001": r})
    change = propose(s, validate("add_to_cart", {"quantity": 1.0, "dish_id": "D0001"}, mcp=True))
    assert change.cart["total"] == 123.45 and change.cart["items"][0]["quantity"] == 1
