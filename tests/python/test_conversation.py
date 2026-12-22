import asyncio

import httpx
import pytest
from test_genie import turn

from apps.api.genie.language import interpret


def parse(message: str):
    return asyncio.run(interpret(message))


@pytest.mark.parametrize(
    ("phrase", "equivalent"),
    [
        (
            "Could you please show me two dosas without peanuts and milk under ₹1,200?",
            "show 2 dosa without peanuts without milk under 1200",
        ),
        ("I'd like a dosa for three people within 35 minutes", "show 3 dosa within 35 min"),
        (
            "Mujhe do paani poori dikha do, bina moongphali aur doodh ke, teen sau rupaye se kam",
            "show 2 pani puri without peanuts without milk under 300",
        ),
        (
            "दो पानी पूरी चाहिए, मूंगफली नहीं, तीन सौ से कम।",
            "show 2 pani puri without peanuts under 300",
        ),
        ("teen idli dikhao, zyada teekha nahi", "show 3 idli mild"),
        (
            "Mujhe do dosa chahiye, ₹300 tak, 30 minute mein",
            "show 2 dosa up to 300 within 30 minutes",
        ),
        ("pehla wala add karo", "add first"),
        ("dusra wala daal do", "add second"),
        ("isko sasta karo", "cheaper alternative"),
        ("इसे दो कर दो", "make it two"),
        ("isko nikaal do", "remove it"),
        ("mere usual dikhao", "my usual"),
        ("can you show me my basket?", "view cart"),
        ("where is my order?", "track my order"),
        ("please make it six", "make it 6"),
        ("show me rice for ten", "show 10 rice"),
    ],
)
def test_conversational_equivalence(phrase: str, equivalent: str):
    expected = parse(equivalent)
    assert expected.action != "clarify"
    assert parse(phrase) == expected


@pytest.mark.parametrize(
    "message",
    [
        "Can you cancel my order?",
        "remove it?",
        "could you add first?",
        "add first nahi",
        "we are two people, four are Jain under 400",
        "we are three people, one has a kiwi allergy under 500",
        "haan par ek aur add karo",
        "haan nahi",
        "do ya teen dosa",
        "kal kuch manga do",
        "order dosa without peanuts and mystery",
        "do dosa mat order karo",
        "haan, cancel",
        "order rice under ₹1,2",
        "order rice without groundnuts or milk",
        "दो या तीन इडली",
        "yes please add first",
        "haan please",
        "please confirm",
        "show dosa dairy nahi ya egg nahi",
        "add do dosa nahi",
        "nahi add first",
        "order dosa bina xyz ke",
    ],
)
def test_uncertain_or_mixed_requests_do_not_authorize(message: str):
    assert parse(message).action == "clarify"


@pytest.mark.integration
def test_group_request_and_followups(shop: httpx.Client):
    result = turn(
        shop,
        "We're five people, two are Jain and one has a peanut allergy. Figure something out under ₹1,200.",
    )
    assert result["calls"] == ["view_cart", "search_restaurants"] and result["options"]
    assert all(
        d["jain_friendly"] and "peanut" not in d["allergens"] and 5 * d["price"] < 1200
        for d in result["options"]
    )
    result = turn(shop, "also without soy", result)
    assert result["calls"] == ["view_cart", "search_restaurants"]
    result = turn(shop, "under 900", result)
    assert result["options"] and result["cart"]["items"] == []
    result = turn(shop, "pehla wala add karo", result)
    assert result["card"] and result["cart"]["items"][0]["quantity"] == 5
    rules = result["cart"]["effective_constraints"]
    assert rules["diet"] == "jain" and rules["max_total"] == 899.99
    assert set(rules["exclude_allergens"]) == {"peanut", "dairy", "soy"}
    assert "place_order" not in result["calls"] and "nahi" in result["reply"]
    mixed = turn(shop, "haan par ek aur add karo", result)
    assert mixed["calls"] == ["view_cart"] and not mixed.get("card")
    assert not turn(shop, "haan", mixed).get("order")


@pytest.mark.integration
def test_budget_question_and_tightening(shop: httpx.Client):
    s = turn(shop, "Bhai kuch accha sa manga de, zyada mehenga nahi.")
    assert s["calls"] == ["view_cart"] and "budget" in s["reply"].lower()
    s = turn(shop, "teen sau rupaye", s)
    assert s["options"] and all(d["price"] <= 300 for d in s["options"])
    s = turn(shop, "show two test cumin without peanuts under 270", s)
    s = turn(shop, "also under 500", s)
    assert {d["dish_id"] for d in s["options"]} == {"D9501", "D9502"}
    s = turn(shop, "also without soy", s)
    s = turn(shop, "add D9501", s)
    assert s["cart"]["total"] == 260.50
    assert s["cart"]["effective_constraints"]["max_total"] == 269.99
    assert "peanut" in s["cart"]["effective_constraints"]["exclude_allergens"]
    assert "soy" in s["cart"]["effective_constraints"]["exclude_allergens"]


@pytest.mark.integration
def test_uncertain_refinement_cannot_reuse_old_options(shop: httpx.Client):
    s = turn(shop, "show test cumin")
    assert s["options"]
    s = turn(shop, "also without unknown_allergen", s)
    assert not s.get("options") and s["calls"] == ["view_cart"]
    assert turn(shop, "add first", s)["calls"] == ["view_cart"]
    s = turn(shop, "Something like yesterday, but healthier.")
    assert s["calls"] == ["view_cart"] and "?" in s["reply"] and "usual" in s["reply"].lower()


@pytest.mark.integration
def test_hinglish_followup_and_read_only_refinement(shop: httpx.Client):
    s = turn(shop, "show two test cumin under 300")
    s = turn(shop, "aur bina moongfali ke", s)
    assert s["calls"] == ["view_cart", "search_restaurants"] and "2" in s["reply"]
    s = turn(shop, "also mild", s)
    assert [item["dish_id"] for item in s["options"]] == ["D9502"]
    s = turn(shop, "add first", s)
    assert (
        s["cart"]["total"] == 200
        and "peanut" in s["cart"]["effective_constraints"]["exclude_allergens"]
    )
    assert not turn(shop, "remove it?", s).get("card")
    assert turn(shop, "view cart")["cart"]["total"] == 200


@pytest.mark.integration
def test_conflicting_spice_and_explicit_new_search(shop: httpx.Client):
    s = turn(shop, "show spicy test cumin")
    s = turn(shop, "also mild", s)
    assert not s.get("options") and "?" in s["reply"] and s["calls"] == ["view_cart"]
    s = turn(shop, "show spicy test cumin", s)
    s = turn(shop, "show mild options", s)
    assert s["options"] and all(item["spice_level"] <= 2 for item in s["options"])
