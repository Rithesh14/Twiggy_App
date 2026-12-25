import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import httpx
import pytest
from conftest import ORIGIN, PROFILE
from sqlalchemy import Engine, text
from test_genie import turn

from apps.api.commerce.cart import Snapshot
from apps.api.commerce.catalogue import browse
from apps.api.genie.language import interpret


def test_hinglish():
    def parse(s: str):
        return asyncio.run(interpret(s))

    hindi = parse("Do pani puri chahiye, moongfali bilkul nahi, teen sau se kam.")
    assert hindi == parse("show pani puri for two without peanuts under 300")
    assert parse("isko do kar do") == parse("make it two")
    assert parse("kam teekha karo") == parse("swap for less spicy")
    for msg in [
        "kal dosa",
        "haan lekin chai bhi",
        "do ya teen idli",
        "moongfali nahi ya doodh nahi",
        "haan nahi",
    ]:
        assert parse(msg).action == "clarify"


def test_clock():
    profile = dict(
        diet="veg",
        location_source="profile",
        budget_paise=50000,
        allergens=[],
        city="Delhi",
        latitude=20,
        longitude=77,
    )
    vendor = dict(
        id="R001",
        city="Delhi",
        name="Kitchen",
        cuisine="Indian",
        rating=4,
        price_band=1,
        open_hours="09:00-22:00",
        is_open=True,
        latitude=20,
        longitude=77,
    )
    dishes = {
        name: dict(
            id=name,
            restaurant_id="R001",
            name=name,
            price_paise=10000,
            spice_level=2,
            prep_minutes=15,
            rating=4.9 if name == "Idli" else 4,
            veg_type="veg",
            jain_friendly=True,
            allergens=["peanut"] if name == "Dosa" else [],
        )
        for name in ["Idli", "Biryani", "Dosa"]
    }

    def choices(minute: int) -> list[str]:
        s = Snapshot(
            {"cart_id": "fixture", "revision": 0},
            profile,
            [],
            dishes,
            {"R001": vendor},
            minute=minute,
        )
        result = browse(s, {"exclude_allergens": ["peanut"]})
        return [d["name"] for r in result["restaurants"] for d in r["matches"]]

    assert choices(630) == ["Idli", "Biryani"]
    assert choices(1140) == ["Biryani", "Idli"]
    assert choices(180) == []
    dishes["Biryani"]["name"] = "Biryani (Coastal) (Large)"
    lunch = Snapshot(
        {"cart_id": "fixture", "revision": 0}, profile, [], dishes, {"R001": vendor}, minute=720
    )
    assert browse(lunch, {"query": "biryani coastal large"})["restaurants"]
    assert not browse(lunch, {"query": "biryani coastal regular"})["restaurants"]
    assert not browse(lunch, {"query": "()"})["restaurants"]
    dishes["Biryani"]["name"] = "Biryani"
    # Only eligible recent dishes, with frequency before recency.
    recent = Snapshot(
        {"cart_id": "fixture", "revision": 0},
        profile,
        [],
        dishes,
        {"R001": vendor},
        minute=630,
        usual={"Idli": (1, 1), "Biryani": (2, 3), "Dosa": (3, 2)},
    )
    result = browse(recent, {"prefer_usual": True, "exclude_allergens": ["peanut"]})
    assert [d["name"] for d in result["restaurants"][0]["matches"]] == ["Biryani", "Idli"]


def test_optional_budget_contracts_and_policy():
    from decimal import Decimal

    from pydantic import ValidationError

    from apps.api.commerce.cart import propose, review
    from apps.api.commerce.policy import Restrictions, limits
    from apps.api.contracts import Evaluation, Profile

    with pytest.raises(ValidationError):
        Evaluation.model_validate({"city": "Pune", "diet": "veg", "allergens": [], "budget": None})
    with pytest.raises(ValidationError):
        Evaluation.model_validate({"city": "Pune", "diet": "veg", "allergens": []})

    base: dict[str, Any] = {"city": "Pune", "diet": "veg", "allergens": [], "address": "Unit 12"}
    omitted = Profile.model_validate(base)
    explicit_none = Profile.model_validate({**base, "budget": None})
    zero = Profile.model_validate({**base, "budget": 0})
    capped = Profile.model_validate({**base, "budget": Decimal("500.25")})
    assert omitted.budget is None and omitted.paise is None
    assert explicit_none.budget is None and explicit_none.paise is None
    assert zero.budget == Decimal(0) and zero.paise == 0
    assert capped.budget == Decimal("500.25") and capped.paise == 50025
    with pytest.raises(ValidationError):
        Profile.model_validate({**base, "budget": -1})

    unlimited = limits({"diet": "veg", "allergens": [], "budget_paise": None}, {}, {})
    assert unlimited == Restrictions("veg", [], None, None)
    assert "max_total" not in unlimited.public()

    req_capped = limits(
        {"diet": "veg", "allergens": [], "budget_paise": None},
        {},
        {"max_total": 300, "strict_under": True},
    )
    assert req_capped.cap_paise == 29999 and req_capped.public()["max_total"] == 299.99

    cart_capped = limits(
        {"diet": "veg", "allergens": [], "budget_paise": None},
        {"diet": "veg", "cap_paise": 25000, "excluded": []},
        {},
    )
    assert cart_capped.cap_paise == 25000

    p: dict[str, Any] = {
        "diet": "veg",
        "allergens": [],
        "budget_paise": None,
        "city": "Pune",
        "latitude": 18,
        "longitude": 73,
    }
    r = {
        "city": "Pune",
        "latitude": 18,
        "longitude": 73,
        "is_open": True,
        "open_hours": "10:00-23:00",
    }
    d: dict[str, Any] = {
        "id": "D0001",
        "restaurant_id": "R001",
        "name": "Feast",
        "veg_type": "veg",
        "jain_friendly": True,
        "allergens": [],
        "spice_level": 2,
        "price_paise": 250000,
        "prep_minutes": 15,
    }
    s = Snapshot({"cart_id": "local", "revision": 0}, p, [], {"D0001": d}, {"R001": r})
    added = propose(s, {"dish_id": "D0001", "quantity": 1})
    assert added.rules is not None and added.rules.cap_paise is None
    assert "max_total" not in added.cart["effective_constraints"]
    assert added.cart["total"] == 2500 and not added.cart["blockers"]
    assert (
        review(s, [{"dish_id": "D0001", "quantity": 1, "min_spice": 0, "max_spice": 5}], unlimited)[
            "can_preview"
        ]
        is True
    )
    blocked = review(
        s, [{"dish_id": "D0001", "quantity": 1, "min_spice": 0, "max_spice": 5}], req_capped
    )
    assert "BUDGET_EXCEEDED" in blocked["blockers"]


@pytest.mark.integration
def test_memory(shop: httpx.Client, owner: Engine):
    assert shop.get("/api/memory").json() == {"enabled": False}
    assert shop.put("/api/memory", json={"action": "enable"}).is_success
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    placed = turn(shop, "yes", turn(shop, "review order"))
    assert not turn(shop, "my usual").get("options")
    with owner.begin() as db:
        db.execute(
            text(
                "update twiggy.orders set placed_at=now()-interval '160 seconds',next_due_at=now()-interval '145 seconds' where id=:id"
            ),
            {"id": placed["order"]["order_id"]},
        )
    assert turn(shop, "track my order")["order"]["status"] == "DELIVERED"
    usual = turn(shop, "my usual")
    assert [x["dish_id"] for x in usual["options"]] == ["D9501"]
    assert usual["cart"]["items"] == [] and "search_restaurants" in usual["calls"]
    preview = turn(shop, "add D9501", usual)
    assert preview["card"] and "place_order" not in preview["calls"]
    assert turn(shop, "yes", preview)["order"]["order_id"] != placed["order"]["order_id"]
    assert shop.put("/api/profile", json={**PROFILE, "budget": 100}).is_success
    assert not turn(shop, "my usual")["options"]
    assert shop.put("/api/profile", json=PROFILE).is_success
    assert shop.put("/api/memory", json={"action": "clear"}).is_success
    assert not turn(shop, "my usual")["options"]
    assert shop.put("/api/memory", json={"action": "disable"}).json() == {"enabled": False}
    assert not turn(shop, "my usual").get("options")


def action(c: httpx.Client, op: str, **kwargs: Any) -> httpx.Response:
    return c.post("/api/groups", json={"action": op, **kwargs})


@pytest.mark.integration
def test_group(shop: httpx.Client, owner: Engine):
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    made = action(shop, "create", restaurant_id="R001", limit=3000)
    assert made.is_success
    group = made.json()
    key = group["cart_id"]
    with httpx.Client(base_url=shop.base_url, headers={"Origin": ORIGIN}, trust_env=False) as other:
        assert other.post(
            "/api/auth/signup",
            json={
                "email": f"member-{uuid4()}@twiggy.example",
                "password": "Local fixtures 2026!",
                "first_name": "Priya",
                "last_name": "Sharma",
            },
        ).is_success
        assert other.put("/api/profile", json={**PROFILE, "allergens": ["egg"]}).is_success
        invite = group["invite"]
        assert "Local block" not in action(other, "inspect", invite=invite).text
        assert "cart_id" not in action(other, "inspect", invite=invite).json()
        own_inspect = action(shop, "inspect", invite=invite).json()
        assert own_inspect["already_member"] is True and own_inspect["cart_id"] == key
        dup = action(shop, "join", invite=invite, consent=True, limit=150)
        assert dup.status_code == 409 and dup.json()["error"] == "ALREADY_MEMBER"
        assert not action(other, "join", invite=invite, limit=150).is_success
        joined = action(other, "join", invite=invite, consent=True, limit=150).json()
        assert joined["member_name"] == "Priya Sharma"
        assert "address" not in str(joined) and "Local block" not in str(joined)
        assert {"seat": joined["seat"], "name": "Priya Sharma"} in action(
            shop, "read", cart_id=key
        ).json()["members"]

        def add(c: httpx.Client, v: int, dish: str = "D9501"):
            return c.patch("/api/cart", json=dict(cart_id=key, dish_id=dish, expected_version=v))

        def info():
            return action(shop, "read", cart_id=key).json()

        v = joined["cart"]["version"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(add, other, v)
            second = pool.submit(add, shop, v)
            assert sorted([first.result().status_code, second.result().status_code]) == [200, 409]

        def version() -> int:
            return info()["cart"]["version"]

        missing = other if info()["mine"] else shop
        assert add(missing, version()).is_success
        assert info()["cart"]["total"] == 260.5
        assert not add(other, version()).is_success
        assert not add(other, version(), "D9504").is_success
        assert not add(shop, version(), "D9507").is_success

        def preview(c: httpx.Client):
            return c.post(
                "/api/orders/preview", json={"cart_id": key, "expected_version": version()}
            )

        assert not preview(other).is_success
        assert other.put("/api/profile", json={**PROFILE, "budget": 100}).is_success
        capped_read = action(other, "read", cart_id=key).json()
        assert capped_read["profile_capped"] is True
        assert capped_read["effective_limit"] == 100
        assert capped_read["remaining"] == 0
        assert "BUDGET_EXCEEDED" in info()["cart"]["blockers"]
        assert not preview(shop).is_success
        assert other.put("/api/profile", json={**PROFILE, "allergens": ["egg"]}).is_success
        quote = preview(shop).json()["confirmation_id"]
        assert other.patch(
            "/api/cart",
            json={
                "cart_id": key,
                "operation": "remove",
                "dish_id": "D9501",
                "expected_version": version(),
            },
        ).is_success
        assert info()["cart"]["total"] == 130.25
        assert not other.patch(
            "/api/cart",
            json={
                "cart_id": key,
                "operation": "remove",
                "dish_id": "D9501",
                "expected_version": version(),
            },
        ).is_success
        assert not shop.post("/api/orders/place", json={"confirmation_id": quote}).is_success
        assert action(
            shop, "revoke", cart_id=key, seat=joined["seat"], expected_version=version()
        ).is_success
        assert not action(other, "read", cart_id=key).is_success
        assert not action(other, "join", invite=invite, consent=True, limit=150).is_success
        fresh = preview(shop).json()["confirmation_id"]
        placed = shop.post("/api/orders/place", json={"confirmation_id": fresh}).json()
        assert placed["order"]["total"] == 130.25
        assert shop.get("/api/cart").json()["cart"]["total"] == 130.25
        assert not other.post(
            "/api/orders/track", json={"order_id": placed["order"]["order_id"]}
        ).is_success
        assert placed["order"]["order_id"] in action(shop, "list").json()["receipts"]
        assert not action(other, "list").json()["receipts"]
        new = action(shop, "create", restaurant_id="R001", limit=100).json()
        joined_again = action(other, "join", invite=new["invite"], consent=True, limit=100).json()
        assert action(
            other, "leave", cart_id=new["cart_id"], expected_version=joined_again["cart"]["version"]
        ).is_success
        assert not action(other, "read", cart_id=new["cart_id"]).is_success
        new = action(shop, "create", restaurant_id="R001", limit=100).json()
        with owner.begin() as db:
            db.execute(
                text(
                    "update twiggy.shared_carts set expires_at=now()-interval '1 minute' where cart_id=:id"
                ),
                {"id": new["cart_id"]},
            )
        assert not action(other, "join", invite=new["invite"], consent=True, limit=100).is_success


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("CATALOGUE_DIR"), reason="needs private catalogue")
def test_language_pair(shop: httpx.Client):
    assert shop.put(
        "/api/profile",
        json={
            **PROFILE,
            "city": "Mumbai",
            "latitude": 19.0527,
            "longitude": 72.871245,
            "allergens": [],
        },
    ).is_success
    for phrase in [
        "Do pani puri chahiye, moongfali bilkul nahi, teen sau se kam.",
        "show pani puri for two without peanuts under 300",
    ]:
        options = turn(shop, phrase)
        while options.get("has_more") and "D1228" not in [d["dish_id"] for d in options["options"]]:
            options = turn(shop, "more", options)
        result = turn(shop, "add D1228", options)
        assert result["cart"]["total"] == 272 and result["card"]
        assert "peanut" in result["cart"]["effective_constraints"]["exclude_allergens"]
        assert not turn(shop, "remove it", result)["cart"]["items"]


@pytest.mark.integration
def test_group_approval(shop: httpx.Client):
    group = action(shop, "create", restaurant_id="R001", limit=3000).json()
    key = group["cart_id"]
    cart = shop.patch(
        "/api/cart",
        json={"cart_id": key, "expected_version": group["cart"]["version"], "dish_id": "D9506"},
    ).json()["cart"]
    preview = shop.post(
        "/api/orders/preview", json={"cart_id": key, "expected_version": cart["version"]}
    ).json()
    assert preview["requires_second_confirmation"]

    def approve(token: str):
        return shop.post(
            "/api/orders/place", json={"confirmation_id": token, "request_id": str(uuid4())}
        ).json()

    first = approve(preview["confirmation_id"])
    assert first["code"] == "RECONFIRM_REQUIRED" and first["expires_at"] == preview["expires_at"]
    assert not approve(preview["confirmation_id"])["ok"]
    assert approve(first["confirmation_id"])["order"]["total"] == 2000.01
    assert not approve(first["confirmation_id"])["ok"]


@pytest.mark.integration
def test_expired_chat_does_not_block_withdrawal(shop: httpx.Client, owner: Engine):
    assert shop.put("/api/memory", json={"action": "enable"}).is_success
    key = shop.get("/api/cart").json()["cart"]["cart_id"]
    with owner.begin() as db:
        db.execute(
            text("""insert into twiggy.genie_threads (user_id,revision,data,active,lease_until)
            select user_id,0,'{}',gen_random_uuid(),clock_timestamp()+interval '45 seconds'
            from twiggy.carts where cart_id=:key"""),
            {"key": key},
        )
    assert shop.put("/api/memory", json={"action": "disable"}).status_code == 409
    with owner.begin() as db:
        db.execute(
            text("""update twiggy.genie_threads set lease_until=clock_timestamp()-interval '1 second'
            where user_id=(select user_id from twiggy.carts where cart_id=:key)"""),
            {"key": key},
        )
    assert shop.put("/api/memory", json={"action": "disable"}).json() == {"enabled": False}


@pytest.mark.integration
def test_group_unlimited_owner_keeps_member_limit(shop: httpx.Client):
    assert shop.put("/api/profile", json={**PROFILE, "budget": None}).status_code == 200
    group = action(shop, "create", restaurant_id="R001", limit=200).json()
    key = group["cart_id"]
    assert "max_total" not in group["cart"]["effective_constraints"]
    assert shop.patch(
        "/api/cart",
        json={"cart_id": key, "expected_version": group["cart"]["version"], "dish_id": "D9501"},
    ).is_success
    blocked = shop.patch(
        "/api/cart",
        json={"cart_id": key, "expected_version": group["cart"]["version"] + 1, "dish_id": "D9501"},
    )
    assert blocked.status_code == 422 and blocked.json()["code"] == "BUDGET_EXCEEDED"
