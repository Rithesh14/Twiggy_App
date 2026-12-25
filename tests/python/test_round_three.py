"""Round-three local conversational, UI boundary and service regressions."""

import asyncio
import json
import math
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from conftest import AUTH, ORIGIN, RUNTIME
from fastapi.testclient import TestClient
from test_genie import payload, state, turn

from apps.api.application import create_app
from apps.api.config import Settings
from apps.api.genie.client import Tools
from apps.api.genie.controller import Controller, Reply, Turn
from apps.api.genie.hinglish import localize
from apps.api.genie.language import interpret
from apps.api.mcp import MESSAGES


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("Mujhe soy nahi chalega", {"exclude_allergens": ["soy"]}),
        ("Mujhe soya nahin chalega, dosa dikhao", {"exclude_allergens": ["soy"], "query": "dosa"}),
        ("Actually I am jain", {"diet": "jain"}),
        ("Actually, I'm veg, show me dosa", {"diet": "veg", "query": "dosa"}),
        ("sabse sasta dosa", {"query": "dosa"}),
        ("sabse sasta dosa 300 rupaye tak dikhao", {"query": "dosa", "max_total": 300}),
    ],
)
def test_composed_requests(phrase: str, expected: dict[str, object]):
    i = asyncio.run(interpret(phrase))
    assert i.action == "search" and i.filters == expected
    if "sasta" in phrase:
        assert i.target == "cheapest"
    if "diet" in expected:
        assert i.target == "diet_statement"


@pytest.mark.parametrize(
    "phrase",
    [
        "sabse sasta add dosa",
        "sabse sasta cancel order",
        "Main veg hoon, kuch sasta order karo",
        "Actually, yes",
        "Actually I am jain, order rice",
        "Mujhe xyz nahi chalega",
        "Mujhe soy nahi chalega, add first",
    ],
)
def test_mixed_requests_never_write(phrase: str):
    assert asyncio.run(interpret(phrase)).action == "clarify"


def test_localized_messages():
    assert "1 item hai." in localize(
        "Your basket has 1 item for ₹235. Estimated delivery is 20 minutes."
    )
    assert "2 item hain." in localize(
        "Your basket has 2 items for ₹235. Estimated delivery is 20 minutes."
    )
    assert "gaya" in localize("Order cancelled.")
    assert "gaya" in localize("Order delivered.")
    assert (
        "abhi"
        in localize("Order service unavailable. Check your basket before trying again.").lower()
    )
    assert (
        "profile"
        in localize(
            "Search filters cleared. Your profile and basket limits still apply. What sounds good?"
        ).lower()
    )
    assert localize("Order preparing.") != "Order preparing."


def test_duplicate_kitchen_results_never_create_ambiguous_ordinals():
    tools = AsyncMock()
    dish = dict(dish_id="D9501", name="Rice", price=100)
    vendor = dict(restaurant_id="R001", name="A", matches=[dish])
    tools.call.side_effect = [
        dict(ok=True, cart=dict(version=0, items=[])),
        dict(ok=True, restaurants=[vendor], next_cursor="20"),
        dict(ok=True, restaurants=[vendor], next_cursor=None),
    ]
    c = Controller(
        tools,
        {},
        Turn(turn_id=uuid4(), revision=0, cart_version=0, text="show rice"),
        AsyncMock(),
        None,
    )
    asyncio.run(c.run())
    assert len(c.s["options"]) == 1


def test_unverified_labels_are_explained_in_chat():
    tools = AsyncMock()
    tools.call.side_effect = [
        dict(ok=True, cart=dict(version=0, items=[])),
        dict(ok=False, code="SAFETY_UNKNOWN", message="The food labels could not be verified."),
    ]
    c = Controller(
        tools,
        {},
        Turn(turn_id=uuid4(), revision=0, cart_version=0, text="show rice"),
        AsyncMock(),
        None,
    )
    with pytest.raises(Reply, match="could not be verified"):
        asyncio.run(c.run())
    assert not c.s.get("options") and not c.s.get("card")
    assert "verify" in localize("The food labels could not be verified.")


@pytest.mark.integration
def test_budget_declaration_and_sort(shop: httpx.Client):
    s = turn(shop, "Main veg hoon, kuch sasta dikhao")
    assert s["search_guards"] == {"diet": "veg"} and "budget" in s["reply"]
    assert not s.get("options") and s["calls"] == ["view_cart"]
    s = turn(shop, "300 rupaye", s)
    assert s["options"] and all(d["price"] <= 300 and d["veg_type"] == "veg" for d in s["options"])
    s = turn(shop, "sabse sasta test cumin", s)
    assert [d["price"] for d in s["options"]] == [100, 130.25]
    s = turn(shop, "Mujhe soy nahi chalega", s)
    assert s["search_guards"] == {"diet": "veg", "exclude_allergens": ["soy"]}
    assert s["options"] and all("soy" not in d["allergens"] for d in s["options"])


@pytest.mark.integration
def test_distance_notice_boundaries(shop: httpx.Client):
    p = dict(address="Test destination", city="Mumbai", diet="veg", allergens=[], budget=500)
    first = shop.put("/api/profile", json=p)
    assert first.headers["X-Twiggy-Location"] == "estimated"
    assert "X-Twiggy-Location-Adjusted" not in first.headers
    center = first.json()
    for km, expected in [(39, None), (41, "distant"), (99, "distant"), (101, "estimated")]:
        location = dict(
            latitude=center["latitude"] + math.degrees(km / 6371), longitude=center["longitude"]
        )
        r = shop.put("/api/profile", json={**p, **location})
        assert r.status_code == 200 and r.headers.get("X-Twiggy-Location") == expected
        assert (r.headers.get("X-Twiggy-Location-Adjusted") == "true") == (km > 100)
        assert "_location_notice" not in r.json()


@pytest.mark.integration
def test_food_label_denial_reaches_chat_without_a_menu(
    shop: httpx.Client, monkeypatch: pytest.MonkeyPatch
):
    # The database rejects malformed metadata at insertion. Inject the actual
    # MCP denial at the client boundary and exercise real auth, NDJSON and persistence.
    before = state(shop)
    calls = AsyncMock(
        side_effect=[
            dict(ok=True, cart=before["cart"]),
            dict(ok=False, code="SAFETY_UNKNOWN", message=MESSAGES["SAFETY_UNKNOWN"]),
        ]
    )
    monkeypatch.setattr(Tools, "call", calls)
    config = Settings.model_validate(
        dict(
            database_url=RUNTIME,
            web_origin=ORIGIN,
            supabase_public_key="local",
            supabase_auth_url=AUTH,
            log_level="silent",
        )
    )
    with TestClient(create_app(config), base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        client.cookies.set("twiggy_session", shop.cookies["twiggy_session"])
        response = client.post("/api/chat", json=payload(before, "rice dikhao"))
        final = json.loads(response.text.splitlines()[-1])["state"]
    assert "verify nahi" in final["reply"] and not final.get("card") and not final.get("options")
    assert [call.args[0] for call in calls.await_args_list] == ["view_cart", "search_restaurants"]
    assert final["cart"] == before["cart"]


def test_conflicting_duplicate_dish_prevents_automatic_selection():
    tools = AsyncMock()

    def vendor(price: int):
        return dict(
            restaurant_id="R001",
            name="A",
            matches=[dict(dish_id="D9501", name="Rice", price=price)],
        )

    tools.call.side_effect = [
        dict(ok=True, cart=dict(version=0, items=[])),
        dict(ok=True, restaurants=[vendor(100)], next_cursor="20"),
        dict(ok=True, restaurants=[vendor(105)]),
    ]
    c = Controller(
        tools,
        {},
        Turn(turn_id=uuid4(), revision=0, cart_version=0, text="add rice"),
        AsyncMock(),
        None,
    )
    assert "menu changed" in asyncio.run(c.run())
    assert tools.call.await_count == 3 and not c.s["options"] and not c.s.get("card")
