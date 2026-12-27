"""Read-only, grounded delivery follow-ups over authenticated loopback MCP."""

import asyncio

import httpx
import pytest
from conftest import PROFILE
from sqlalchemy import Engine, text
from test_extras import action
from test_genie import state, turn
from test_shared_sync import guest as guest
from test_shared_sync import start

from apps.api.genie.language import interpret


@pytest.mark.parametrize(
    ("phrase", "limit"),
    [
        ("Show dosa from Sweet Corner 85 within 25 minutes", 25),
        ("Show dosa from Sweet Corner 85 under 25 min", 24),
        ("Show dosa from Sweet Corner 85 in half an hour", 30),
        ("Show dosa from Sweet Corner 85 within an hour", 60),
    ],
)
def test_deadline_after_kitchen_name(phrase: str, limit: int):
    i = asyncio.run(interpret(phrase, None))
    assert i.action == "search"
    assert i.filters == {
        "query": "dosa",
        "restaurant_name": "sweet corner 85",
        "max_eta_minutes": limit,
    }


@pytest.mark.parametrize(
    "phrase",
    [
        "show dosa under 1 minute",
        "show food in 0 minutes",
        "show pizza in 20 or 35 minutes",
        "show idli in 12.5 minutes",
    ],
)
def test_invalid_deadline_never_becomes_a_price_or_ignored(phrase: str):
    assert asyncio.run(interpret(phrase, None)).action == "clarify"


@pytest.mark.integration
def test_explain_options_and_keep_selection(shop: httpx.Client):
    offers = turn(shop, "show test cumin")
    first = offers["options"][0]
    answer = turn(shop, "How long will the first one take?", offers)
    assert answer["calls"] == ["view_cart", "get_menu"]
    assert f"{first['eta_minutes']} min" in answer["reply"]
    assert f"{first['prep_minutes']} min" in answer["reply"] and "travel" in answer["reply"]
    minutes = first["eta_minutes"]
    within = turn(shop, f"Can I get the first one within {minutes} minutes?", answer)
    assert "fits" in within["reply"] and within["calls"] == ["view_cart", "get_menu"]
    strict = turn(shop, f"Can I get the first one in under {minutes} minutes?", within)
    assert "exceeds" in strict["reply"] and strict["options"] == offers["options"]
    assert strict["cart"] == offers["cart"]
    distance = turn(shop, "How far is the first option?", strict)
    assert "km" in distance["reply"] and "straight" in distance["reply"]
    hours = turn(shop, "What time does it close?", distance)
    assert "IST" in hours["reply"] and "close" in hours["reply"].lower()
    hours = turn(shop, "Is this kitchen still open?", hours)
    assert "IST" in hours["reply"] and "open" in hours["reply"]
    assert hours["options"] == offers["options"]
    chosen = turn(shop, "add the first one", hours)
    assert chosen["cart"]["items"][0]["dish_id"] == first["dish_id"]
    assert chosen["delivery"]["prep_minutes"] == first["prep_minutes"]


@pytest.mark.integration
def test_slowest_dish_and_city_estimate(shop: httpx.Client):
    profile = {k: v for k, v in PROFILE.items() if k not in {"latitude", "longitude"}}
    assert shop.put("/api/profile", json={**profile, "use_city_estimate": True}).is_success
    for did in ["D9501", "D9502"]:
        assert shop.patch("/api/cart", json={"dish_id": did, "quantity": 2}).is_success
    current = state(shop)
    detail = current["delivery"]
    assert detail["location_source"] == "city_median"
    assert detail["prep_minutes"] == 20
    assert detail["travel_minutes"] + 20 == current["cart"]["eta_minutes"]
    assert "delivery" not in shop.get("/api/cart").json()["cart"]
    for phrase, word in [
        ("What is my ETA?", "city"),
        ("How is delivery time calculated?", "longest"),
        ("Kitna time lagega?", "minute"),
        ("How far is it?", "km"),
        ("Is this restaurant open?", "IST"),
    ]:
        answer = turn(shop, phrase)
        assert answer["calls"] == ["view_cart"]
        assert word in answer["reply"]
        assert answer["cart"] == current["cart"]
        assert "latitude" not in str(answer) and "longitude" not in str(answer)


@pytest.mark.integration
def test_missing_context_and_ambiguous_options(shop: httpx.Client):
    reply = turn(shop, "How long will delivery take?")
    assert reply["calls"] == ["view_cart"] and "?" in reply["reply"] and "min" not in reply["reply"]
    formula = turn(shop, "How do you calculate the ETA?")
    assert (
        "longest" in formula["reply"]
        and "straight" in formula["reply"]
        and "18 km/h" in formula["reply"]
    )
    offers = turn(shop, "show test cumin")
    assert len(offers["options"]) >= 2
    reply = turn(shop, "How long will it take?", offers)
    assert reply["calls"] == ["view_cart"] and "?" in reply["reply"]
    assert reply["options"] == offers["options"]
    assert not reply["cart"]["items"]
    follow = turn(shop, "the second one", reply)
    assert follow["calls"] == ["view_cart", "get_menu"]
    assert f"{offers['options'][1]['eta_minutes']} min" in follow["reply"]
    assert follow["cart"] == reply["cart"] and follow["options"] == offers["options"]
    minutes = offers["options"][1]["eta_minutes"]
    again = turn(shop, f"Can I get it within {minutes} minutes?", follow)
    assert again["calls"] == ["view_cart", "get_menu"]
    assert f"{minutes} min" in again["reply"] and "fits" in again["reply"]
    assert "option 2" in again["reply"].lower()
    assert again["cart"] == reply["cart"]
    quickest = min(d["eta_minutes"] for d in offers["options"])
    revised = turn(shop, f"Actually, under {quickest + 1} minutes", again)
    assert revised["calls"] == ["view_cart", "search_restaurants"]
    assert revised["options"] == [o for o in offers["options"] if o["eta_minutes"] == quickest]
    assert revised["cart"] == follow["cart"]
    sorted_reply = turn(shop, "Which one will arrive fastest?", revised)
    assert sorted_reply["calls"] == ["view_cart", "search_restaurants"]
    assert sorted_reply["options"][0]["eta_minutes"] == quickest
    assert f"{quickest} min" in sorted_reply["reply"]
    assert sorted_reply["cart"] == follow["cart"]


@pytest.mark.integration
def test_closed_after_search_does_not_repeat_old_quote(shop: httpx.Client, owner: Engine):
    offers = turn(shop, "show test cumin")
    try:
        with owner.begin() as db:
            db.execute(text("update twiggy.restaurants set is_open=false where id='R001'"))
        closed = turn(shop, "What is the ETA for the first option?", offers)
        assert "closed" in closed["reply"].lower() and "min" not in closed["reply"]
        assert not closed.get("options")
        assert "add_to_cart" not in turn(shop, "add the first one", closed)["calls"]
    finally:
        with owner.begin() as db:
            db.execute(text("update twiggy.restaurants set is_open=true where id='R001'"))


@pytest.mark.integration
def test_placed_time_is_not_a_countdown(shop: httpx.Client):
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    placed = turn(shop, "yes", turn(shop, "checkout"))
    answer = turn(shop, "When will my order arrive?", placed)
    assert answer["calls"] == ["view_cart", "track_order"]
    assert "simulat" in answer["reply"].lower()
    assert (
        "original" in answer["reply"].lower()
        and f"{placed['order']['eta_minutes']} min" in answer["reply"]
    )
    answer = turn(shop, "When will I get my order?", answer)
    assert "track_order" in answer["calls"] and "simulat" in answer["reply"].lower()
    stopped = turn(shop, "cancel my order", answer)
    assert stopped["order"]["status"] == "CANCELLED"
    again = turn(shop, "Mera order kab aayega?", stopped)
    assert "cancel" in again["reply"].lower() and "min" not in again["reply"]


@pytest.mark.integration
def test_host_sees_group_delivery(shop: httpx.Client, guest: httpx.Client):
    room = start(shop)
    joined = action(guest, "join", invite=room["invite"], limit=500, consent=True).json()
    args = dict(
        cart_id=room["cart_id"], expected_version=joined["cart"]["version"], dish_id="D9501"
    )
    assert guest.patch("/api/cart", json=args).is_success
    host = action(shop, "read", cart_id=room["cart_id"]).json()
    assert host["delivery"]["prep_minutes"] == 20
    member = action(guest, "read", cart_id=room["cart_id"]).json()
    assert "delivery" not in member and "delivery" not in member["cart"]


@pytest.mark.integration
def test_closed_basket_only_offers_verified_hours(shop: httpx.Client, owner: Engine):
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    with owner.begin() as db:
        original = db.execute(
            text("select open_hours from twiggy.restaurants where id='R001'")
        ).scalar_one()
    try:
        with owner.begin() as db:
            db.execute(
                text("update twiggy.restaurants set open_hours='10:00-19:00' where id='R001'")
            )
        answer = turn(shop, "What is my ETA?")
        assert (
            "closed" in answer["reply"].lower()
            and "10:00" in answer["reply"]
            and "tomorrow" in answer["reply"]
        )
        assert "min" not in answer["reply"] and "distance_km" not in answer["delivery"]
        assert "min" not in turn(shop, "show my basket", answer)["reply"]
        with owner.begin() as db:
            db.execute(
                text("update twiggy.restaurants set open_hours='18:00-02:00' where id='R001'")
            )
        hours = turn(shop, "What are the opening hours?")
        assert (
            "18:00" in hours["reply"] and "02:00" in hours["reply"] and "tomorrow" in hours["reply"]
        )
    finally:
        with owner.begin() as db:
            db.execute(
                text("update twiggy.restaurants set open_hours=:hours where id='R001'"),
                {"hours": original},
            )


@pytest.mark.integration
def test_multiple_items_explain_effective_prep(shop: httpx.Client):
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    offers = turn(shop, "show test cumin special")
    dish = offers["options"][0]
    assert dish["prep_minutes"] == 12
    assert dish["basket_prep_minutes"] == 20
    assert dish["travel_minutes"] + 20 == dish["eta_minutes"]
    reply = turn(shop, "How long will the first one take?", offers)
    assert "20 min prep" in reply["reply"] and "longest" in reply["reply"]


@pytest.mark.parametrize(
    "phrase",
    [
        "show me idli in under 25 minutes from Sweet Corner 85 under ₹400",
        "show me idli from Sweet Corner 85 under ₹400 and in under 25 minutes",
    ],
)
def test_delivery_and_price_are_separate(phrase: str):
    i = asyncio.run(interpret(phrase, None))
    assert i.filters == dict(
        query="idli",
        restaurant_name="sweet corner 85",
        max_total=400,
        strict_under=True,
        max_eta_minutes=24,
    )


def test_hinglish_minutes_preserves_deadline():
    assert asyncio.run(interpret("20 min me kya milega?", None)).filters == {"max_eta_minutes": 20}
