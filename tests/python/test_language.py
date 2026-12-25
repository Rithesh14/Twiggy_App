import asyncio
from typing import Any

import httpx
import pytest

from apps.api.genie.language import Google, interpret


@pytest.mark.parametrize(
    "unsafe",
    [
        '{"intent":"place_order"}',
        '{"intent":"search","query":"unsafe"}',
        '{"intent":"search","query":"rice","price":1}',
    ],
)
def test_provider_cannot_authorize_a_write(unsafe: str):
    def mock(r: httpx.Request) -> httpx.Response:
        assert r.url.host == "generativelanguage.googleapis.com"
        assert "Local block" not in r.content.decode()
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": unsafe}]}}]}
        )

    provider = Google("fixture", "model", httpx.MockTransport(mock))
    assert asyncio.run(interpret("show rice", provider)).action == "clarify"


def test_scripted_language_and_outage():
    async def query(text: str, response: Any) -> str:
        provider = Google("fixture", "model", httpx.MockTransport(response))
        return (await interpret(text, provider)).action

    def ok(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": '{"intent":"search","query":"rice"}'}]}}
                ]
            },
        )

    def timeout(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("offline")

    assert asyncio.run(query("show rice", ok)) == "search"
    assert asyncio.run(query("show rice", timeout)) == "unavailable"
    result = asyncio.run(
        interpret("add dosa under 300", Google("fixture", "model", httpx.MockTransport(timeout)))
    )
    assert result.action == "unavailable"
    assert result.filters == {"query": "dosa", "max_total": 300, "strict_under": True}
    assert asyncio.run(query("yes", timeout)) == "approve"
    assert asyncio.run(query("yes but add a drink", ok)) == "clarify"


def test_scoped_constraints_and_references():
    proposal = asyncio.run(
        interpret("order something spicy veg, without peanuts, under ₹300 and within 30 min")
    )
    assert proposal.action == "pick" and "query" not in proposal.filters
    assert asyncio.run(interpret("add dosa and rice")).action == "clarify"
    assert asyncio.run(interpret("order from Missing Vendor 001")).action == "search"
    assert asyncio.run(interpret("swap it for something less spicy")).target == "it"
    assert asyncio.run(interpret("order veg and non-veg")).action == "clarify"
    assert asyncio.run(interpret("order something without no gluten")).action == "clarify"
    assert asyncio.run(interpret("order something with no peanuts")).filters[
        "exclude_allergens"
    ] == ["peanut"]
    assert (
        asyncio.run(
            interpret("show spicy veg options, peanut-free, under ₹300 in 30 minutes")
        ).filters["max_eta_minutes"]
        == 30
    )
    assert asyncio.run(interpret("order something from")).action == "clarify"
    assert asyncio.run(interpret("make it two and remove D0001")).action == "clarify"
    who = asyncio.run(interpret("who are you?"))
    assert who.action == "social" and who.target == "about"


@pytest.mark.parametrize(
    ("sentence", "filters"),
    [
        (
            "order anything mild below 500 that arrives within 25 min, I'm veg",
            {
                "diet": "veg",
                "max_spice_level": 2,
                "max_total": 500,
                "strict_under": True,
                "max_eta_minutes": 25,
            },
        ),
        ("find a light vegetarian lunch", {"diet": "veg", "cuisine": "Healthy"}),
        (
            "show desserts below 280",
            {"cuisine": "Desserts", "max_total": 280, "strict_under": True},
        ),
        (
            "chinese options, I am allergic to peanuts",
            {"cuisine": "Chinese", "exclude_allergens": ["peanut"]},
        ),
        ("order 4 veg biryanis for the team", {"diet": "veg", "quantity": 4, "query": "biryani"}),
        ("show dinner without milk", {"exclude_allergens": ["dairy"]}),
        ("order from Kitchen 13, whatever they recommend", {"restaurant_name": "kitchen 13"}),
    ],
)
def test_general_food_phrasing(sentence: str, filters: dict[str, Any]):
    result = asyncio.run(interpret(sentence))
    assert result.filters == filters


def test_vague_and_contradictory_requests():
    for message in (
        "anything delicious",
        "something good",
        "order 3 rice for two",
        "order dessert and dinner",
    ):
        assert asyncio.run(interpret(message)).action == "clarify"
    assert asyncio.run(interpret("order something nice")).action == "clarify"
    assert asyncio.run(interpret("order 11")).action == "clarify"
    assert asyncio.run(interpret("show rice for lunch")).meal == "lunch"


def test_help_is_local():
    for message in ("what?", "Hello!", "help", "What can you do?"):
        assert asyncio.run(interpret(message)).action == "help"


def test_outage_lists_matches_without_writes():
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from apps.api.genie.controller import Controller, Turn

    tools = AsyncMock()
    tools.call.side_effect = [
        {"ok": True, "cart": {"version": 0}},
        {
            "ok": True,
            "restaurants": [
                {
                    "name": "Kitchen",
                    "restaurant_id": "R0001",
                    "matches": [{"name": "dosa", "dish_id": "D0001"}],
                }
            ],
        },
    ]
    provider = AsyncMock()
    provider.suggest.side_effect = httpx.ReadTimeout("offline")
    turn = Turn(turn_id=uuid4(), revision=0, cart_version=0, text="add dosa")
    controller = Controller(tools, {}, turn, AsyncMock(), provider)
    assert "local menu" in asyncio.run(controller.run())
    assert [call.args[0] for call in tools.call.await_args_list] == [
        "view_cart",
        "search_restaurants",
    ]
    assert controller.s["options"][0]["dish_id"] == "D0001"


@pytest.mark.parametrize(
    "text,query",
    [
        ("anything to eat at the range of 400-700 rs?", None),
        ("show me something between ₹400 and ₹700", None),
        ("dosa 400 to 700 rupees", "dosa"),
        ("Kuch dosa me hai kya 400-700rs ke ander?", "dosa"),
        ("kuch dosa mein hai kya 400–700 rs ke andar?", "dosa"),
        ("show dosa from Rs. 400 to Rs. 700", "dosa"),
        ("400-700", None),
    ],
)
def test_budget_bands(text: str, query: str | None):
    i = asyncio.run(interpret(text))
    assert i.action == "search"
    assert i.minimum_paise == 40000 and i.filters["max_total"] == 700
    assert i.filters.get("query") == query
    assert not i.filters.get("strict_under")


@pytest.mark.parametrize(
    "text",
    [
        "700-400 rs",
        "-400-700",
        "400-700 minutes",
        "400-700 under 300",
        "400-700 and add dosa",
        "yes 400-700",
        "400-700 or 800-900",
        "₹400.555-700",
        "400-700 and cancel",
        "400-700 without mystery",
    ],
)
def test_ambiguous_bands_do_not_search_or_write(text: str):
    assert asyncio.run(interpret(text)).action == "clarify"


@pytest.mark.parametrize("size", ["large", "combo", "special", "regular"])
def test_spoken_variant(size: str):
    for query in [f"egg biryani {size}", f"egg biryani ({size})", f"{size} egg biryani"]:
        result = asyncio.run(interpret("add " + query))
        assert result.action == "named"
        assert result.filters["query"] == f"egg biryani ({size})"
    assert asyncio.run(interpret(f"add egg biryani {size}?")).action == "clarify"


@pytest.mark.parametrize(
    "prefix", ["under ", "below ₹", "less than Rs. ", "I mean under ", "i mean, under ₹"]
)
@pytest.mark.parametrize("suffix", ["", "?", " rs?", " rupees", "rs"])
def test_conversational_caps(prefix: str, suffix: str):
    for amount in ("1", "99.99", "700", "1,000", "2000.01"):
        i = asyncio.run(interpret(f"{prefix}{amount}{suffix}"))
        assert i.action == "search"
        assert i.filters == {"max_total": float(amount.replace(",", "")), "strict_under": True}


def test_ranges_work_with_restrictions():
    i = asyncio.run(interpret("show mild dosa between 400 and 500 without peanuts"))
    assert i.filters == {
        "query": "dosa",
        "max_total": 500,
        "max_spice_level": 2,
        "exclude_allergens": ["peanut"],
    }
    assert i.minimum_paise == 40000
    for prompt in ["order anything 400-500", "add dosa 400-500", "show chicken 400-500"]:
        assert asyncio.run(interpret(prompt)).action == "search"


def test_range_matrix():
    async def verify():
        for dish in ("dosa", "egg biryani", "rice", "idli", "paneer"):
            for lead in ("show me ", "find ", "show ", ""):
                for a, b in (
                    (1, 99),
                    (100, 500),
                    (400, 700),
                    (500, 500),
                    (300, 1000),
                    (1.25, 400.75),
                ):
                    for form in (
                        "{}-{}",
                        "₹{}–₹{}",
                        "between {} and {}",
                        "{} to {}",
                        "from {} to {}",
                        "{}-{}rs ke andar",
                        "{}-{}rs ke ander",
                        "{} - {} rs",
                        "Rs. {} to Rs. {}",
                        "{}—{} rupees",
                    ):
                        prompt = lead + dish + " " + form.format(a, b) + "?"
                        i = await interpret(prompt)
                        assert i.action == "search" and i.minimum_paise == int(a * 100), prompt
                        assert i.filters == {"query": dish, "max_total": b}, prompt

    asyncio.run(verify())
