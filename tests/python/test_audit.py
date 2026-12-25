"""Offline regression cases from the follow-up audit, separate from supplied evaluation."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from conftest import AUTH, ORIGIN, RUNTIME
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_genie import payload, state, turn

from apps.api.application import create_app
from apps.api.commerce.policy import distance
from apps.api.commerce.wire import Denial, query_fields, validate
from apps.api.config import Settings
from apps.api.delegation import Delegations, Grant
from apps.api.genie.controller import Controller
from apps.api.genie.hinglish import SIGNAL
from apps.api.genie.language import interpret
from apps.api.logs import request_record


@pytest.mark.parametrize(
    ("text", "filters"),
    [
        ("Kuch teekha dikhao", {"min_spice_level": 4}),
        ("Kuch tikha", {"min_spice_level": 4}),
        ("bhai kuch accha batao", {}),
        ("desserts for dinner", {"cuisine": "Desserts"}),
        ("dinner ke liye kuch mild dikhao", {"max_spice_level": 2}),
        ("Show me dosa instead", {"query": "dosa"}),
    ],
)
def test_search_variations(text: str, filters: dict[str, object]):
    i = asyncio.run(interpret(text))
    assert (i.action, i.filters) == ("search", filters)


def test_invalid_ordinal_and_language():
    assert asyncio.run(interpret("add option 5")).action == "clarify"
    assert SIGNAL.search("mera order kahan hai")
    assert not SIGNAL.search("show me kamut or matka kulfi")


def test_bad_coordinates():
    with pytest.raises(Denial):
        distance(dict(latitude=True, longitude=0), dict(latitude=0, longitude=0))


def test_clock_and_logging():
    assert Settings.model_validate({"twiggy_clock_ist": ""}).twiggy_clock_ist is None
    assert (
        request_record("GET", "/api/restaurants/R001/menu", 200, 10)["route"]
        == "/api/restaurants/{restaurant_id}/menu"
    )


def test_previous_grants_removed():
    grants = Delegations()
    token = grants.issue(Grant(uuid4(), uuid4(), "test", "view_cart", {}, deadline=0))
    grants.issue(Grant(uuid4(), uuid4(), "test", "view_cart", {}))
    assert token not in grants.active


def test_history_read_contract():
    assert validate("search_restaurants", query_fields([("prefer_usual", "true")])) == {
        "prefer_usual": True
    }


def test_origin_host():
    settings = Settings.model_validate(
        dict(
            database_url=RUNTIME,
            supabase_auth_url=AUTH,
            supabase_public_key="test",
            web_origin="https://[2001:db8::1]",
            log_level="silent",
        )
    )
    client = TestClient(create_app(settings), base_url="https://[2001:db8::1]")
    assert client.get("/healthz", headers={"Host": "unknown.invalid"}).status_code in {400, 403}
    assert client.get("/healthz").status_code == 200
    assert client.get("/mcp").status_code == 401


@pytest.mark.integration
def test_browse_keeps_cart_focus(shop: httpx.Client):
    s = turn(shop, "show test cumin")
    s = turn(shop, "add first", s)
    s = turn(shop, "show test cumin special", s)
    s = turn(shop, "add first", s)
    assert len(s["cart"]["items"]) == 2
    s = turn(shop, "show test cumin", s)
    s = turn(shop, "make it two", s)
    assert {d["dish_id"]: d["quantity"] for d in s["cart"]["items"]} == {"D9501": 1, "D9502": 2}
    s = turn(shop, "remove the first item", s)
    assert len(s["cart"]["items"]) == 1
    s = turn(shop, "remove cumin", s)
    assert not s["cart"]["items"]


@pytest.mark.integration
def test_switch_and_budget_explanation(shop: httpx.Client):
    s = turn(shop, "show pizza between 210 and 300 within 1 minute")
    s = turn(shop, "actually, I want test cumin instead", s)
    assert len(s["options"]) == 2
    s = turn(shop, "actually, under 700", s)
    assert "300" in s["reply"] and "limit" in s["reply"]
    s = turn(shop, "add option 5", s)
    assert "add_to_cart" not in s["calls"]


@pytest.mark.integration
def test_exclusions_across_new_search(shop: httpx.Client):
    p = shop.get("/api/profile").json()
    p.pop("locationSource")
    assert shop.put("/api/profile", json={**p, "diet": "eggetarian", "allergens": []}).is_success
    s = turn(shop, "show test cumin without egg")
    s = turn(shop, "show test egg", s)
    assert not s["options"]
    s = turn(shop, "reset search", s)
    assert not s["cart"]["items"] and not s.get("options")
    s = turn(shop, "show test egg", s)
    assert s["options"]
    s = turn(shop, "I am vegetarian", s)
    s = turn(shop, "show test egg", s)
    assert not s["options"]


@pytest.mark.integration
def test_hinglish_and_trace(shop: httpx.Client):
    s = turn(shop, "Kuch tikha dikhao")
    assert s["options"] and "Kaunsa" in s["reply"]
    assert all(d["spice_level"] >= 4 for d in s["options"])
    s = turn(shop, "pehla wala add karo", s)
    assert "basket" in s["reply"].lower() and "₹" in s["reply"]
    restored = state(shop)
    trace = restored["activity"][-1]
    assert [t["name"] for t in trace] == s["calls"]
    assert len({t["call_id"] for t in trace}) == len(trace)
    assert "pehla" not in str(restored)
    assert "Which" not in turn(shop, "mera order kahan hai", s)["reply"]


@pytest.mark.integration
def test_lease_on_unexpected_error(
    shop: httpx.Client, owner: Engine, monkeypatch: pytest.MonkeyPatch
):
    before = state(shop)

    async def fail(_: Controller) -> str:
        raise RuntimeError("test")

    monkeypatch.setattr(Controller, "run", fail)
    config = Settings.model_validate(
        dict(
            database_url=RUNTIME,
            web_origin=ORIGIN,
            supabase_public_key="local",
            supabase_auth_url=AUTH,
            log_level="silent",
        )
    )
    with TestClient(create_app(config), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        c.cookies.set("twiggy_session", shop.cookies["twiggy_session"])
        body = payload(before, "show test cumin")
        r = c.post("/api/chat", json=body)
        assert "REFRESH_CHAT" in r.text
    with owner.connect() as db:
        assert db.execute(
            text(
                "select active is null and lease_until is null from twiggy.genie_threads join twiggy.genie_turns using(user_id) where turn_id=:turn"
            ),
            {"turn": body["turn_id"]},
        ).scalar_one()
    assert not state(shop).get("card")


@pytest.mark.integration
def test_estimated_eta_source(shop: httpx.Client):
    p = dict(city="Mumbai", diet="eggetarian", allergens=[], budget=2000, address="Fixture")
    first = shop.put("/api/profile", json=p).json()
    assert first["locationSource"] == "city_median"
    remote = shop.put("/api/profile", json={**p, "latitude": 0, "longitude": 0}).json()
    assert remote == first
    assert shop.get("/api/profile").json() == remote
    assert remote["address"] == p["address"]


@pytest.mark.integration
def test_displayed_portions_and_swaps(shop: httpx.Client):
    s = turn(shop, "show two test cumin")
    assert s["options"][0]["quantity"] == 2
    kitchen = s["options"][0]["restaurant"]
    s = turn(shop, "add the first one", s)
    s = turn(shop, "show cheaper options", s)
    assert (
        all(d["restaurant"] == kitchen and d["quantity"] == 2 for d in s["options"])
        and s["options"]
    )
    assert s["cart"]["items"][0]["quantity"] == 2


@pytest.mark.integration
def test_budget_range_and_followup(shop: httpx.Client):
    s = turn(shop, "show test cumin between 100 and 200")
    assert "each" in s["reply"]
    s = turn(shop, "i would like mild options", s)
    assert s["options"] and all(d["spice_level"] <= 2 for d in s["options"])
    s = turn(shop, "what's the cheapest?", s)
    assert s["options"] and s["options"][0]["price"] == min(d["price"] for d in s["options"])
    assert "add_to_cart" not in s["calls"]


@pytest.mark.integration
def test_new_exclusion_blocks_existing_item_checkout(shop: httpx.Client):
    p = shop.get("/api/profile").json()
    p.pop("locationSource")
    assert shop.put("/api/profile", json={**p, "diet": "eggetarian", "allergens": []}).is_success
    s = turn(shop, "show test egg")
    s = turn(shop, "add first", s)
    assert s["card"] and s["cart"]["items"][0]["quantity"] == 1
    s = turn(shop, "show food without egg", s)
    assert not s.get("card")
    s = turn(shop, "review", s)
    assert not s.get("card")
    s = turn(shop, "make it two", s)
    assert not s.get("card") and s["cart"]["items"][0]["quantity"] == 1
    s = turn(shop, "yes", s)
    assert "place_order" not in s["calls"]
    s = turn(shop, "remove it", s)
    assert not s["cart"]["items"]


def test_food_constraints_reach_preview_before_approval():
    from unittest.mock import AsyncMock

    from apps.api.genie.controller import Reply, Turn

    tools = AsyncMock()
    tools.session = "fixture"
    tools.call.return_value = {"ok": False, "message": "fixture"}
    rules = {"exclude_allergens": ["egg"], "diet": "veg"}
    controller = Controller(
        tools,
        {"search_guards": rules},
        Turn(turn_id=uuid4(), revision=0, cart_version=0, text="review"),
        AsyncMock(),
        None,
    )
    controller.cart = {"version": 0}
    with pytest.raises(Reply):
        asyncio.run(controller.review())
    assert tools.call.await_args.args[1]["constraints"] == rules
