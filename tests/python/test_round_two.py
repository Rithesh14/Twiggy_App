"""Reproductions of phase 8 follow-up failures, using synthetic fixtures."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from conftest import ORIGIN, PROFILE
from sqlalchemy import Engine, text
from test_extras import action
from test_genie import state, turn

from apps.api.commerce.cart import Snapshot
from apps.api.commerce.catalogue import browse
from apps.api.commerce.wire import Denial
from apps.api.config import Settings, allowed_hosts, valid_host
from apps.api.db.identity import estimated_point
from apps.api.genie.controller import Controller, Turn, present
from apps.api.genie.hinglish import SIGNAL, localize
from apps.api.genie.language import interpret


def test_disabled_preview_cannot_survive_current_version():
    data = dict(
        card=dict(version=4, expires_at=(datetime.now(UTC) + timedelta(minutes=4)).isoformat()),
        version=4,
    )
    assert present(data, dict(version=4, can_preview=True))["card"]
    assert present(data, dict(version=4, can_preview=False))["card"] is None


@pytest.mark.parametrize(
    ("message", "filters"),
    [
        ("I am veg, show me dosa", dict(query="dosa", diet="veg")),
        ("I'm vegetarian. Find me idli", dict(query="idli", diet="veg")),
        (
            "I am Jain and would like rice under ₹300",
            dict(query="rice", diet="jain", max_total=300, strict_under=True),
        ),
        ("Main veg hoon", dict(diet="veg")),
        ("Main jain hoon, dosa dikhao", dict(diet="jain", query="dosa")),
        ("Mujhe peanut allergy hai", dict(exclude_allergens=["peanut"])),
        (
            "Mujhe moongfali se allergy hai, dosa dikhao",
            dict(exclude_allergens=["peanut"], query="dosa"),
        ),
        ("kuch meetha dikhao", dict(cuisine="Desserts")),
        ("200 se 400 ke beech", dict(max_total=400)),
    ],
)
def test_language_round_two(message: str, filters: dict[str, object]):
    intent = asyncio.run(interpret(message))
    assert intent.action == "search" and intent.filters == filters
    if "diet" in filters:
        assert intent.target == "diet_statement"
    if "beech" in message:
        assert intent.minimum_paise == 20000


@pytest.mark.parametrize(
    "message",
    [
        "Main veg nahi hoon",
        "Mujhe xyz allergy hai",
        "Main veg hoon, add first",
        "Mujhe peanut allergy hai, cancel it",
        "I am veg, order the first one",
    ],
)
def test_declarations_never_authorize_writes(message: str):
    assert asyncio.run(interpret(message)).action == "clarify"


def test_reply_language():
    assert not SIGNAL.search("show me daal")
    assert SIGNAL.search("pehla wala daal do")
    assert "band" in localize(
        "No kitchens are open in your city right now. Please try again later."
    )
    assert "number" in localize(
        "Which basket item do you mean? Use the item number or dish ID in your basket."
    )
    assert "25" in localize(
        "I found no matching dish within 25 minutes. Would you like to try another dish?"
    )
    assert "200" in localize("These keep your total under ₹200. Which one would you like?")
    assert localize("Your basket now has 2 of that dish. Total ₹200. Unexpected warning.").endswith(
        "Unexpected warning."
    )


def test_valid_host_and_clock():
    assert not valid_host(["localhost:00080"], allowed_hosts(None))
    assert Settings.model_validate({"twiggy_clock_ist": "   "}).twiggy_clock_ist is None


def test_location_normalization():
    center = dict(latitude=19.0, longitude=72.0)
    for source, lat in [("city_median", 0), ("address", 19), ("address", 0)]:
        row = dict(latitude=lat, longitude=72.0, location_source=source, address="Local")
        resolved = estimated_point(row, center)
        assert resolved["location_source"] == "city_median"
        assert resolved["latitude"] == 19 and resolved["address"] == "Local"
        assert row["latitude"] == lat
    assert (
        estimated_point(dict(latitude=19.5, longitude=72, location_source="address"), center)[
            "latitude"
        ]
        == 19.5
    )


def test_incomplete_page_cannot_claim_global_best():
    tools = AsyncMock()
    tools.call.side_effect = [
        dict(ok=True, cart=dict(version=1, items=[])),
        dict(
            ok=True,
            restaurants=[
                dict(
                    name="A",
                    restaurant_id="R001",
                    matches=[dict(name="Rice", dish_id="D0001", price=210)],
                )
            ],
            next_cursor="20",
        ),
        dict(
            ok=True,
            restaurants=[
                dict(
                    name="B",
                    restaurant_id="R021",
                    matches=[dict(name="Rice", dish_id="D0002", price=100)],
                )
            ],
            next_cursor=None,
        ),
    ]
    c = Controller(
        tools,
        dict(version=1, filters=dict(query="rice")),
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="cheapest"),
        AsyncMock(),
        None,
    )
    asyncio.run(c.run())
    assert tools.call.await_count == 3 and tools.call.await_args.args[1]["cursor"] == "20"
    assert c.s["options"][0]["dish_id"] == "D0002"


@pytest.mark.integration
def test_closed_after_preview(shop: httpx.Client, owner: Engine):
    r = turn(shop, "show test cumin")
    r = turn(shop, "add first", r)
    assert r["card"]
    with owner.begin() as db:
        db.execute(text("update twiggy.restaurants set is_open=false where id='R001'"))
    try:
        closed = state(shop)
        assert closed["cart"]["version"] == r["cart"]["version"]
        assert not closed["cart"]["can_preview"] and not closed["card"]
        assert "place_order" not in turn(shop, "yes", r)["calls"]
    finally:
        with owner.begin() as db:
            db.execute(text("update twiggy.restaurants set is_open=true where id='R001'"))


@pytest.mark.integration
def test_declarations_and_followups(shop: httpx.Client):
    s = turn(shop, "I am veg, show me test cumin")
    assert len(s["options"]) == 2 and s["search_guards"]["diet"] == "veg"
    s = turn(shop, "Main jain hoon", s)
    assert s["search_guards"]["diet"] == "jain" and "Kaunsa" in s["reply"]
    s = turn(shop, "Mujhe peanut allergy hai", s)
    assert s["search_guards"] == dict(diet="jain", exclude_allergens=["peanut"])
    s = turn(shop, "show test cumin", s)
    assert all(d["jain_friendly"] and "peanut" not in d["allergens"] for d in s["options"])
    assert s["options"] and not s["cart"]["items"]


@pytest.mark.integration
def test_sort_survives_followup(shop: httpx.Client):
    s = turn(shop, "show test cumin")
    s = turn(shop, "sabse sasta", s)
    assert s["options"][0]["price"] == 100
    s = turn(shop, "under 300", s)
    assert [d["price"] for d in s["options"]] == [100, 130.25]
    s = turn(shop, "actually up to 300", s)
    assert "earlier" in s["reply"] and "under" in s["reply"]


@pytest.mark.integration
def test_location_parity(shop: httpx.Client, owner: Engine):
    p = dict(city="Bengaluru", diet="eggetarian", allergens=[], budget=1000, address="Test address")
    response = shop.put("/api/profile", json={**p, "latitude": 0, "longitude": 0})
    assert response.headers.get("X-Twiggy-Location") == "estimated"
    profile = response.json()
    result = shop.get("/api/restaurants").json()
    assert result["location_source"] == profile["locationSource"] == "city_median"
    assert profile["address"] == p["address"]
    assert shop.get("/api/profile").headers.get("X-Twiggy-Location") == "estimated"
    offer = result["restaurants"][0]["matches"][0]
    assert shop.patch("/api/cart", json={"dish_id": offer["dish_id"]}).is_success
    preview = shop.post("/api/orders/preview", json={}).json()
    assert p["address"] in preview["delivery_label"]
    assert preview["cart"]["eta_minutes"] == offer["eta_minutes"]
    order = shop.post(
        "/api/orders/place", json={"confirmation_id": preview["confirmation_id"]}
    ).json()["order"]
    with owner.connect() as db:
        destination = db.scalar(
            text("select destination from twiggy.orders where id=:id"), {"id": order["order_id"]}
        )
    assert destination == dict(
        source="city_median",
        address=p["address"],
        city=p["city"],
        latitude=profile["latitude"],
        longitude=profile["longitude"],
    )
    distance_warning = shop.put(
        "/api/profile",
        json={**p, "latitude": profile["latitude"] + 0.5, "longitude": profile["longitude"]},
    )
    assert distance_warning.headers.get("X-Twiggy-Location") == "distant"
    assert distance_warning.json()["locationSource"] == "address"


def test_unknown_labels_are_distinct_from_no_matching_food():
    vendor = dict(
        id="R001",
        city="Mumbai",
        is_open=True,
        open_hours="00:00-23:59",
        rating=5,
        latitude=19,
        longitude=72,
        cuisine="Indian",
        price_band=1,
        name="Fixture",
    )
    dish = dict(
        id="D0001",
        restaurant_id="R001",
        name="Rice",
        rating=5,
        price_paise=100,
        veg_type="veg",
        jain_friendly=True,
        allergens=None,
        spice_level=0,
        prep_minutes=10,
    )
    s = Snapshot(
        dict(revision=0, cart_id="fixture"),
        dict(
            city="Mumbai",
            diet="veg",
            allergens=[],
            budget_paise=10000,
            location_source="address",
            latitude=19,
            longitude=72,
        ),
        [],
        {"D0001": dish},
        {"R001": vendor},
    )
    assert not browse(s, {"query": "dosa"})["restaurants"]
    with pytest.raises(Denial, match="SAFETY_UNKNOWN"):
        browse(s, {"query": "rice"})
    s.dishes["D0002"] = {**dish, "id": "D0002", "allergens": []}
    assert [d["dish_id"] for d in browse(s, {})["restaurants"][0]["matches"]] == ["D0002"]


@pytest.mark.integration
def test_join_reports_actual_blocker(shop: httpx.Client):
    assert shop.put("/api/profile", json={**PROFILE, "allergens": []}).is_success
    group = action(shop, "create", restaurant_id="R001", limit=3000).json()
    added = shop.patch(
        "/api/cart",
        json=dict(
            cart_id=group["cart_id"], dish_id="D9504", expected_version=group["cart"]["version"]
        ),
    )
    assert added.is_success
    with httpx.Client(base_url=shop.base_url, headers={"Origin": ORIGIN}, trust_env=False) as other:
        assert other.post(
            "/api/auth/signup",
            json={"email": f"join-{uuid4()}@twiggy.example", "password": "Local fixtures 2026!"},
        ).is_success
        assert other.put(
            "/api/profile", json={**PROFILE, "allergens": ["dairy"], "diet": "veg"}
        ).is_success
        denied = action(other, "join", invite=group["invite"], consent=True, limit=150)
        assert denied.json()["error"] == "ALLERGEN_CONFLICT"
        assert action(shop, "read", cart_id=group["cart_id"]).json()["count"] == 1


@pytest.mark.parametrize("message,expected_calls", [("show rice", 6), ("add rice", 4)])
def test_unfinished_search_never_picks_or_writes(message: str, expected_calls: int):
    tools = AsyncMock()
    tools.call.side_effect = [
        dict(ok=True, cart=dict(version=1, items=[])),
        *(dict(ok=True, restaurants=[], next_cursor=str(page * 20)) for page in range(1, 6)),
    ]
    c = Controller(
        tools,
        dict(version=1),
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text=message),
        AsyncMock(),
        None,
    )
    assert "too many kitchens" in asyncio.run(c.run())
    assert tools.call.await_count == expected_calls
    assert not c.s["options"] and not c.s.get("card")


def test_important_context_survives_localization():
    assert "245" in localize(
        "Namaste! Your basket comes to ₹245. Would you like to change it or review it?"
    )
    assert "nahi" in localize("Please review the items, delivery and total before confirming.")
    assert "More details" in localize(
        "Your basket now has 1 of that dish. Total ₹200. Please review the items, delivery and total before confirming. More details"
    )


def test_no_budget_effective_constraints():
    for effective in ({}, {"diet": "veg"}, {"diet": "veg", "max_total": None}):
        cart = dict(
            version=1, items=[], total=0, can_preview=False, effective_constraints=effective
        )
        tools = AsyncMock()
        tools.call.side_effect = [
            dict(ok=True, cart=cart),
            dict(
                ok=True,
                restaurants=[
                    dict(
                        name="A",
                        restaurant_id="R001",
                        cuisine="Indian",
                        open_hours="10:00-23:00",
                        matches=[dict(name="Thali", dish_id="D0001", price=450)],
                    )
                ],
                next_cursor=None,
            ),
        ]
        c = Controller(
            tools,
            dict(version=1),
            Turn(turn_id=uuid4(), revision=0, cart_version=1, text="between 400 and 700"),
            AsyncMock(),
            None,
        )
        reply = asyncio.run(c.run())
        assert "₹400–₹700" in reply and "None" not in reply
        edit_tools = AsyncMock()
        edit_tools.call.return_value = dict(ok=False, code="BUDGET_EXCEEDED", message="over")
        editor = Controller(
            edit_tools,
            dict(version=1),
            Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add first"),
            AsyncMock(),
            None,
        )
        editor.cart = cart
        over = asyncio.run(editor.edit(dict(dish_id="D0001", restaurant_id="R001", quantity=1)))
        assert "budget" in over.lower() and "None" not in over and "₹" not in over
        assert "budget" in localize(over).lower()


def test_zero_match_explanations_and_search_guards():
    from evals.oracle import refusal_reply

    cart = dict(
        version=1,
        items=[],
        total=0,
        can_preview=False,
        effective_constraints=dict(diet="veg", exclude_allergens=["shellfish"], max_total=400),
    )

    def run_empty(
        text: str, guards: dict[str, object] | None = None
    ) -> tuple[str, dict[str, object]]:
        tools = AsyncMock()
        tools.call.side_effect = [dict(ok=True, cart=cart), dict(ok=True, restaurants=[])]
        state: dict[str, object] = dict(version=1)
        if guards is not None:
            state["search_guards"] = guards
        c = Controller(
            tools,
            state,
            Turn(turn_id=uuid4(), revision=0, cart_version=1, text=text),
            AsyncMock(),
            None,
        )
        return asyncio.run(c.run()), state

    reply, state = run_empty("order 10 biryani", dict(diet="veg", exclude_allergens=["peanut"]))
    assert refusal_reply(reply) and reply.count("?") == 1
    assert "veg" in reply and "no shellfish" in reply and "no peanut" in reply
    assert "400" in reply and "10 portions" in reply and "reset search" in reply
    assert state["search_guards"] == dict(diet="veg", exclude_allergens=["peanut"])

    vendor_reply, _ = run_empty(
        "order from Missing Kitchen 7, whatever they recommend",
        dict(exclude_allergens=["peanut"]),
    )
    assert refusal_reply(vendor_reply) and "couldn't match" in vendor_reply.lower()
    assert vendor_reply.count("?") == 1 and "open kitchen" in vendor_reply
    assert "reset search" in vendor_reply and "no peanut" in vendor_reply

    plain_reply, _ = run_empty("show rice")
    assert refusal_reply(plain_reply) and plain_reply.count("?") == 1
    assert "reset search" not in plain_reply and "no shellfish" in plain_reply

    loc = localize(reply)
    assert "reset search" in loc and "no peanut" in loc and loc.count("?") == 1


def test_delegated_order_with_diet_declaration():
    i = asyncio.run(
        interpret(
            "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"
        )
    )
    assert i.action == "pick" and i.target == "diet_statement"
    assert i.filters == dict(
        diet="veg",
        exclude_allergens=["peanut"],
        max_total=300,
        strict_under=True,
        max_eta_minutes=30,
        min_spice_level=4,
    )
    band = asyncio.run(interpret("order something between 400 and 700, I am veg"))
    assert band.action == "search" and band.target == "diet_statement"
    assert asyncio.run(interpret("I am veg, order the first one")).action == "clarify"


def test_cart_version_bump_keeps_search_guards():
    tools = AsyncMock()
    tools.call.side_effect = [
        dict(ok=True, cart=dict(version=2, items=[], total=0, can_preview=False)),
        dict(ok=True, restaurants=[]),
    ]
    state: dict[str, object] = dict(
        version=1,
        options=[dict(dish_id="D0001")],
        focus="D0001",
        search_guards=dict(diet="veg", exclude_allergens=["peanut"]),
    )
    c = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=1, cart_version=2, text="show dosa"),
        AsyncMock(),
        None,
    )
    asyncio.run(c.run())
    assert state["search_guards"] == dict(diet="veg", exclude_allergens=["peanut"])
    assert "focus" not in state and state["options"] == []
