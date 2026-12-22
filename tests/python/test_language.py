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
