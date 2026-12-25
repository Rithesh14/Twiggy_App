"""Follow-up searches run on their own module-scoped server and signup quota."""

import asyncio
import csv
import os
from pathlib import Path

import httpx
import pytest
from test_genie import turn

from apps.api.commerce.catalogue import dish_text
from apps.api.genie.language import interpret

pytestmark = pytest.mark.integration


def test_bands_and_corrections(shop: httpx.Client):
    s = turn(shop, "show test cumin 130.25-130.25")
    assert [d["dish_id"] for d in s["options"]] == ["D9501"]
    s = turn(shop, "I mean under 130.25?", s)
    assert [d["dish_id"] for d in s["options"]] == ["D9502"]
    s = turn(shop, "show test cumin 140-200", s)
    assert not s["options"] and "140" in s["reply"]
    s = turn(shop, "I mean under 200?", s)
    assert {d["dish_id"] for d in s["options"]} == {"D9501", "D9502"}
    s = turn(shop, "show 2 test cumin 250-400", s)
    assert [d["dish_id"] for d in s["options"]] == ["D9501"]
    s = turn(shop, "add first", s)
    assert s["cart"]["total"] == 260.5 and s["card"]
    s = turn(shop, "show test cumin 360-365", s)
    assert [d["dish_id"] for d in s["options"]] == ["D9502"]
    s = turn(shop, "show test cumin 401-500", s)
    assert not s["options"] and s["cart"]["effective_constraints"]["max_total"] == 400


def test_band_keeps_committed_cart_cap(shop: httpx.Client):
    s = turn(shop, "show 2 test cumin 250-270")
    s = turn(shop, "add first", s)
    assert s["cart"]["effective_constraints"]["max_total"] == 270
    s = turn(shop, "show test cumin 360-365", s)
    assert not s["options"] and "270" in s["reply"]


@pytest.mark.skipif(not os.getenv("CATALOGUE_DIR"), reason="requires local catalogue")
def test_mumbai_menu_conversation(shop: httpx.Client):
    assert shop.put(
        "/api/profile",
        json={
            "address": "Local fixture",
            "city": "Mumbai",
            "diet": "eggetarian",
            "allergens": [],
            "budget": 2000,
        },
    ).is_success
    s = turn(shop, "anything to eat at the range of 400-700 rs?")
    assert s["options"] and all(400 <= d["price"] <= 700 for d in s["options"])
    s = turn(shop, "I mean under 700?", s)
    assert s["options"] and all(d["price"] < 700 for d in s["options"])
    for _ in range(2):
        s = turn(shop, "Show me egg dishes", s)
        assert s["options"]
        s = turn(shop, "add egg biryani large", s)
        assert len(s["options"]) > 1 and all(
            d["name"] == "Egg Biryani (Large)" for d in s["options"]
        )
        assert not s["cart"]["items"] and "add_to_cart" not in s["calls"]
    s = turn(shop, "Kuch dosa me hai kya 400-500rs ke ander?", s)
    assert "search_restaurants" in s["calls"]
    assert all("dosa" in d["name"].lower() and 400 <= d["price"] <= 500 for d in s["options"])
    assert len(s["options"]) == 3
    assert all(d["price"] == 409 for d in s["options"])
    s = turn(shop, "show egg biryani large", s)
    first = s["options"][0]["dish_id"]
    s = turn(shop, "add first", s)
    assert (
        s["cart"]["items"][0]["dish_id"] == first and s["card"] and "place_order" not in s["calls"]
    )


def test_typed_variant_keeps_basket_constraints(shop: httpx.Client):
    s = turn(shop, "show 2 test cumin 190-220")
    assert [d["dish_id"] for d in s["options"]] == ["D9502"]
    s = turn(shop, "add test cumin special", s)
    assert s["cart"]["total"] == 200 and s["cart"]["effective_constraints"]["max_total"] == 220
    assert "place_order" not in s["calls"]


@pytest.mark.skipif(not os.getenv("CATALOGUE_DIR"), reason="requires local catalogue")
def test_spoken_menu_labels():
    async def count_misses() -> int:
        missed = 0
        with (Path(os.environ["CATALOGUE_DIR"]) / "dishes.csv").open(
            encoding="utf-8-sig", newline=""
        ) as stream:
            for row in csv.DictReader(stream):
                label = row["name"]
                if "(" not in label:
                    continue
                intent = await interpret("add " + label.replace("(", "").replace(")", ""))
                query = intent.filters.get("query", "")
                if (
                    not query
                    or dish_text(query) not in dish_text(label)
                    or intent.action != "named"
                ):
                    missed += 1
        return missed

    assert asyncio.run(count_misses()) == 0
