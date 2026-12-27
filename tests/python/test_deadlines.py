"""Delivery times must stay separate from price and selection in both chat modes."""

import asyncio

import httpx
import pytest
from sqlalchemy import Engine
from sqlalchemy import text as sql
from test_checkout_races import user
from test_genie import state, turn

from apps.api.genie.delivery import question
from apps.api.genie.language import interpret


@pytest.mark.parametrize(
    ("text", "limit", "query"),
    [
        ("Show dosa under 2 hours", 119, "dosa"),
        ("Show dosa within 2 hrs", 120, "dosa"),
        ("What can you deliver in the next 30 minutes?", 30, None),
        ("Show me something that can be delivered within 25 minutes", 25, None),
        ("Show me something that can arrive in 20 mins", 20, None),
        ("Show food within 30m", 30, None),
        ("What can I get in 30 minutes or less?", 30, None),
        ("Dosa delivered in half an hour", 30, "dosa"),
    ],
)
def test_deadline_units(text: str, limit: int, query: str | None):
    i = asyncio.run(interpret(text))
    assert i.action == "search"
    assert i.filters == {"max_eta_minutes": limit, **({"query": query} if query else {})}


@pytest.mark.parametrize(
    "text",
    [
        "Show food within 1000 minutes",
        "Show food under 30 seconds",
        "Show dosa under 1.5 hours",
        "Show food in 20–30 minutes",
        "Show food between 10 and 20 minutes",
        "Order food under 1 hour 20 minutes",
        "Order food within 20 or 30 minutes",
    ],
)
def test_unclear_delivery_limit_never_becomes_money(text: str):
    i = asyncio.run(interpret(text))
    assert (i.action, i.target, i.filters) == ("clarify", "deadline", {})


@pytest.mark.parametrize("text", ["Actually, under 25 minutes", "I mean within 24 minutes"])
def test_deadline_refinement(text: str):
    i = asyncio.run(interpret(text))
    assert i.action == "refine" and i.filters == {"max_eta_minutes": 24}


def test_option_deadline_and_active_order_reference():
    q = question("Can I get the second one within half an hour?")
    assert q and q.position == 2 and q.deadline == 30
    for text in ["How long until my food gets here?", "How long will my order take?"]:
        q = question(text)
        assert q and q.topic == "order"


def test_fastest_delivery_wording():
    i = asyncio.run(interpret("Show me the fastest delivery options"))
    assert (i.action, i.target) == ("sort", "fastest")


@pytest.mark.integration
@pytest.mark.parametrize(("dish", "stages"), [("D9501", 1), ("D9506", 2)])
def test_displayed_cart_equals_frozen_quote_at_every_stage(
    shop: httpx.Client, owner: Engine, dish: str, stages: int
):
    actor = user(shop, owner)
    assert shop.patch("/api/cart", json={"dish_id": dish}).is_success
    review = turn(shop, "checkout")
    for stage in range(1, stages + 1):
        assert review["card"]["stage"] == stage and not review.get("order")
        with owner.connect() as db:
            frozen = db.execute(
                sql(
                    "select snapshot->'cart' from twiggy.quotes where user_id=:uid and stage=:stage"
                ),
                {"uid": actor, "stage": stage},
            ).scalar_one()
        for page in [review, state(shop)]:
            assert page["cart"] == frozen
            facts = page["delivery"]
            assert facts["prep_minutes"] + facts["travel_minutes"] == frozen["eta_minutes"]
        review = turn(shop, "yes", review)
    assert review["order"]["status"] == "PLACED" and not review.get("delivery")
