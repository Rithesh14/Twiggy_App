"""Regression checks for conversational shopping and constraint retention."""

import asyncio
import os

import httpx
import pytest
from test_genie import turn

from apps.api.genie.language import interpret


@pytest.mark.parametrize(
    ("request_text", "filters"),
    [
        ("I'm hungry. What's good today?", {}),
        ("What can I get within 25 minutes?", {"max_eta_minutes": 25}),
        ("What can you deliver in 30 minutes?", {"max_eta_minutes": 30}),
        ("Something sweet after dinner", {"cuisine": "Desserts"}),
        ("Show me something filling under ₹300", {"max_total": 300, "strict_under": True}),
        (
            "I’m allergic to peanuts. Show me something spicy.",
            {"min_spice_level": 4, "exclude_allergens": ["peanut"]},
        ),
        ("Bina moongfali ke kuch dikhao", {"exclude_allergens": ["peanut"]}),
        ("20 minute mein kya mil sakta hai?", {"max_eta_minutes": 20}),
        ("Actually, under ₹400.", {"max_total": 400, "strict_under": True}),
        ("Only mild ones.", {"max_spice_level": 2}),
        ("Make sure it's not too spicy.", {"max_spice_level": 2}),
        ("Actually, I want dosa instead.", {"query": "dosa"}),
        ("I would like idli instead", {"query": "idli"}),
    ],
)
def test_interprets_requests(request_text: str, filters: dict[str, object]):
    intent = asyncio.run(interpret(request_text))
    assert intent.action == "search" and intent.filters == filters


@pytest.mark.parametrize(
    "text",
    [
        "add the first one?",
        "add first and second",
        "add the second option instead of the first",
        "yes, add the first one",
        "actually, order dosa instead",
        "I want dosa instead and cancel my order",
        "please don't add the first one",
        "add both",
        "yes, but make it three",
        "order 1000 dosas",
        "add a vegan egg dish",
        "show dairy-free dishes without unknown",
        "order it or remove it",
        "make it three and pay",
        "actually yes",
        "add the first one without peanuts",
    ],
)
def test_no_ambiguous_action(text: str):
    assert asyncio.run(interpret(text)).action == "clarify"


@pytest.mark.integration
def test_existing_remote_point(shop: httpx.Client):
    profile = shop.get("/api/profile").json()
    profile.pop("locationSource")
    assert shop.put("/api/profile", json={**profile, "latitude": 0, "longitude": 0}).is_success
    s = turn(shop, "show test cumin")
    assert s["options"] and all(d["eta_minutes"] < 180 for d in s["options"])
    s = turn(shop, "add first", s)
    assert s["card"] and s["cart"]["eta_minutes"] < 180


@pytest.mark.integration
def test_refine_select_and_edit(shop: httpx.Client):
    s = turn(shop, "show test cumin under ₹700 without peanuts")
    s = turn(shop, "Actually, under ₹400.", s)
    assert {d["dish_id"] for d in s["options"]} == {"D9501", "D9502"}
    s = turn(shop, "Only mild ones.", s)
    assert [d["dish_id"] for d in s["options"]] == ["D9502"]
    s = turn(shop, "Add the first one.", s)
    assert s["cart"]["total"] == 100 and s["card"]
    assert s["cart"]["effective_constraints"]["max_total"] == 399.99
    assert "peanut" in s["cart"]["effective_constraints"]["exclude_allergens"]
    for msg, qty in [("Make it three.", 3), ("Make it two instead.", 2), ("Show my basket.", 2)]:
        s = turn(shop, msg, s)
        assert s["cart"]["items"][0]["quantity"] == qty and s["cart"]["total"] == 100 * qty
        assert "place_order" not in s["calls"]
    s = turn(shop, "remove it", s)
    assert s["cart"]["items"] == [] and not s.get("card")


@pytest.mark.integration
def test_pivot_and_ordinal(shop: httpx.Client):
    s = turn(shop, "Show me something missing")
    assert not s["options"]
    s = turn(shop, "Actually, I want test cumin instead.", s)
    s = turn(shop, "Anything under ₹300?", s)
    assert {d["dish_id"] for d in s["options"]} == {"D9501", "D9502"}
    second = s["options"][1]["dish_id"]
    s = turn(shop, "Add the second option.", s)
    assert s["cart"]["items"][0]["dish_id"] == second and s["card"]
    s = turn(shop, "make it three", s)
    assert s["cart"]["items"][0]["quantity"] == 1 and not s.get("card")
    assert "place_order" not in turn(shop, "yes", s)["calls"]
    s = turn(shop, "remove it")
    s = turn(shop, "show test cumin", s)
    s = turn(shop, "add first", s)
    s = turn(shop, "show me the cheaper options", s)
    assert s["options"]
    s = turn(shop, "actually, under ₹50", s)
    assert not s["options"]
    s = turn(shop, "add the first one", s)
    assert "add_to_cart" not in s["calls"]


@pytest.mark.integration
def test_language_and_pending_preference(shop: httpx.Client):
    s = turn(shop, "Bhai kuch sasta dikhao")
    assert "kitna" in s["reply"]
    s = turn(shop, "I'm hungry. What's good today?", s)
    assert s["options"] and "Kaunsa" not in s["reply"]
    for greeting in ["hello", "hi"]:
        s = turn(shop, greeting, s)
        assert greeting in s["reply"].lower() and s["calls"] == ["view_cart"]
    s = turn(shop, "I want something spicy but affordable", s)
    assert "budget" in s["reply"] and not s["options"]
    s = turn(shop, "under 300", s)
    assert s["options"] and all(d["spice_level"] >= 4 and d["price"] < 300 for d in s["options"])
    s = turn(shop, "I want something spicy but affordable", s)
    s = turn(shop, "₹300", s)
    assert s["options"] and all(d["spice_level"] >= 4 and d["price"] <= 300 for d in s["options"])
    s = turn(shop, "Mere liye kuch accha suggest karo", s)
    assert "?" in s["reply"] and "show dosa" not in s["reply"]


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("CATALOGUE_DIR"), reason="needs original local menu")
def test_local_menu_replay(shop: httpx.Client):
    profile = dict(
        city="Mumbai", diet="eggetarian", allergens=[], budget=2000, address="Local test"
    )
    assert shop.put("/api/profile", json=profile).is_success
    s = turn(shop, "I'm hungry. What's good today?")
    assert s["options"]
    s = turn(shop, "Anything to eat between 400 and 700 rs?", s)
    assert s["options"] and all(400 <= d["price"] <= 700 for d in s["options"])
    s = turn(shop, "Show me something filling under ₹300", s)
    assert s["options"] and all(d["price"] < 300 for d in s["options"])
    s = turn(shop, "I want something spicy but affordable", s)
    assert "budget" in s["reply"] and not s["options"]
    s = turn(shop, "What can I get within 25 minutes?", s)
    assert s["options"] and all(d["eta_minutes"] <= 25 for d in s["options"])
    s = turn(shop, "Show me egg biryani large", s)
    assert s["options"] and all(d["name"] == "Egg Biryani (Large)" for d in s["options"])
    s = turn(shop, "Something sweet after dinner", s)
    assert not s["options"] and "dessert" in s["reply"].lower()
    s = turn(shop, "Show me vegetarian Chinese food under ₹500", s)
    assert s["options"] and all(
        d["eta_minutes"] < 180 and d["veg_type"] == "veg" and d["price"] < 500 for d in s["options"]
    )
    s = turn(shop, "Kuch dosa me hai kya 400-500rs ke ander?", s)
    assert s["options"] and "Kaunsa" in s["reply"]
    s = turn(shop, "Bhai kuch sasta dikhao", s)
    assert "budget" in s["reply"]
    s = turn(shop, "Mujhe paneer chahiye 300 rupaye tak", s)
    assert s["options"] and all(
        "paneer" in d["name"].lower() and d["price"] <= 300 for d in s["options"]
    )
    s = turn(shop, "Zyada teekha nahi chahiye", s)
    assert s["options"] and all(
        "paneer" in d["name"].lower() and d["spice_level"] <= 2 for d in s["options"]
    )
    s = turn(shop, "Do idli chahiye", s)
    assert s["options"] and "2" in s["reply"]
    s = turn(shop, "Bina moongfali ke kuch dikhao", s)
    assert s["options"] and all("peanut" not in d["allergens"] for d in s["options"])
    s = turn(shop, "I want something spicy but affordable", s)
    s = turn(shop, "₹300", s)
    assert s["options"] and all(d["spice_level"] >= 4 and d["price"] <= 300 for d in s["options"])
    s = turn(shop, "Mere liye kuch accha suggest karo", s)
    assert "?" in s["reply"] and "show dosa" not in s["reply"]
    s = turn(shop, "20 minute mein kya mil sakta hai?", s)
    assert s["options"] and all(d["eta_minutes"] <= 20 for d in s["options"])
    assert not s["cart"]["items"]
    s = turn(shop, "Show me pizza.", s)
    s = turn(shop, "Actually, I want dosa instead.", s)
    s = turn(shop, "Anything under ₹300?", s)
    s = turn(shop, "Make sure it's not too spicy.", s)
    assert s["options"] and all(
        "dosa" in d["name"].lower() and d["price"] < 300 and d["spice_level"] <= 2
        for d in s["options"]
    )
    choice = s["options"][1]
    s = turn(shop, "Add the second option.", s)
    assert s["cart"]["items"][0]["dish_id"] == choice["dish_id"] and s["card"]
    s = turn(shop, "remove it", s)
    assert not s["cart"]["items"]
    s = turn(shop, "Show me paneer dishes.", s)
    expected = s["options"][0]
    s = turn(shop, "Add the first one.", s)
    assert s["cart"]["items"][0]["dish_id"] == expected["dish_id"]
    s = turn(shop, "Make it three.", s)
    assert s["cart"]["items"][0]["quantity"] == 3


@pytest.mark.integration
def test_typed_change_cannot_discard_limits(shop: httpx.Client):
    s = turn(shop, "show test cumin without peanuts under 120")
    assert s["options"]
    s = turn(shop, "add test bigger", s)
    assert "add_to_cart" not in s["calls"] and not s["cart"]["items"]
    s = turn(shop, "show test cumin without peanuts under 120", s)
    s = turn(shop, "actually, I want test cumin special instead", s)
    s = turn(shop, "add the first one", s)
    rules = s["cart"]["effective_constraints"]
    assert rules["max_total"] == 119.99 and "peanut" in rules["exclude_allergens"]
    assert s["cart"]["total"] == 100
    s = turn(shop, "what's my total?", s)
    assert "100" in s["reply"] and s["calls"] == ["view_cart"]
    s = turn(shop, "make it two", s)
    assert s["cart"]["total"] == 100 and "119.99" in s["reply"] and not s.get("card")


@pytest.mark.integration
def test_non_order_chat_and_cheaper_results(shop: httpx.Client):
    for msg in ["Hey, how are you?", "thank you", "good evening", "namaste"]:
        s = turn(shop, msg)
        assert s["calls"] == ["view_cart"] and "show dosa" not in s["reply"]
    s = turn(shop, "show test cumin")
    s = turn(shop, "Show me the cheaper options.", s)
    assert [d["price"] for d in s["options"]] == [100]
    assert not s["cart"]["items"]
    s = turn(shop, "add the second option", s)
    assert s["calls"] == ["view_cart"] and not s.get("card")
    s = turn(shop, "add the first option", s)
    assert s["cart"]["total"] == 100 and s["card"]
    s = turn(shop, "yes, but add a drink", s)
    assert s["calls"] == ["view_cart"] and not s.get("card")
    assert "place_order" not in turn(shop, "yes", s)["calls"]


@pytest.mark.integration
def test_restricted_ingredient_stays_excluded(shop: httpx.Client):
    profile = shop.get("/api/profile").json()
    profile.pop("locationSource")
    assert shop.put(
        "/api/profile", json={**profile, "allergens": [], "diet": "eggetarian"}
    ).is_success
    s = turn(shop, "show test cumin without egg")
    s = turn(shop, "add test egg", s)
    assert not s["cart"]["items"] and not s["options"]
    assert "add_to_cart" not in s["calls"]
    s = turn(shop, "show spicy test cumin without egg under 150", s)
    s = turn(shop, "only mild ones", s)
    assert not s["options"] and "?" in s["reply"]
    s = turn(shop, "add test egg", s)
    assert not s["cart"]["items"] and not s["options"]
    assert "add_to_cart" not in s["calls"]
    s = turn(shop, "show spicy test cumin without egg under 150", s)
    s = turn(shop, "only mild ones", s)
    s = turn(shop, "mild", s)
    assert [d["dish_id"] for d in s["options"]] == ["D9502"]


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("CATALOGUE_DIR"), reason="requires private catalogue")
def test_egg_budget_sequence(shop: httpx.Client):
    profile = dict(
        city="Mumbai", diet="eggetarian", allergens=[], budget=2000, address="Test delivery"
    )
    assert shop.put("/api/profile", json=profile).is_success
    s = turn(shop, "Show me egg dishes under ₹700.")
    s = turn(shop, "Actually, under ₹400.", s)
    s = turn(shop, "Only mild ones.", s)
    assert s["options"] and all(
        "egg" in d["name"].lower() and d["price"] < 400 and d["spice_level"] <= 2
        for d in s["options"]
    )
    choice = s["options"][0]
    s = turn(shop, "Add the first one.", s)
    assert s["cart"]["items"][0]["dish_id"] == choice["dish_id"]
    assert s["cart"]["effective_constraints"]["max_total"] == 399.99
    s = turn(shop, "Make it two.", s)
    expected = 2 if choice["price"] * 2 < 400 else 1
    assert s["cart"]["items"][0]["quantity"] == expected
    s = turn(shop, "Show my basket.", s)
    assert s["cart"]["total"] == expected * choice["price"]
    assert str(s["cart"]["total"]) in s["reply"] and "place_order" not in s["calls"]


@pytest.mark.integration
def test_profile_change_discards_menu(shop: httpx.Client):
    s = turn(shop, "show test cumin")
    assert s["options"]
    p = shop.get("/api/profile").json()
    p.pop("locationSource")
    assert shop.put("/api/profile", json={**p, "budget": 20}).is_success
    after = shop.get("/api/chat").json()
    assert not after["options"]
    assert "add_to_cart" not in turn(shop, "add the first one", after)["calls"]


def test_previous_build_offers_expire():
    from apps.api.genie.controller import present

    legacy = present(
        {"options": [{"eta_minutes": 25174}], "version": 1, "has_more": True}, {"version": 1}
    )
    assert legacy["options"] == [] and not legacy["has_more"]
