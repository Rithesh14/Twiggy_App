"""Black-box parity on controlled local offers. The only actor selector is a cookie or bearer."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from conftest import ORIGIN, PROFILE, edit
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration


def test_browse_and_rank(shop: httpx.Client, servers: tuple[str, str]):
    for route in ("/api/restaurants", "/api/restaurants/R001/menu"):
        url = route + "?query=Test%20cumin&limit=1"
        r = shop.get(url)
        assert r.status_code == 200 and r.json() == shop.get(servers[0] + url).json()
    assert r.json()["dishes"][0]["dish_id"] == "D9501" and r.json()["next_cursor"] == "1"
    assert shop.get(url + "&cursor=1").json()["dishes"][0]["dish_id"] == "D9502"
    assert (
        shop.get("/api/restaurants?query=Test%20cumin&max_price=110&min_spice_level=4").json()[
            "restaurants"
        ]
        == []
    )
    assert shop.get("/api/restaurants?city=Pune").json()["code"] == "CITY_CONFLICT"
    for query in [
        "?limit=2&limit=1",
        "?max_price=1.001",
        "?strict_under=false",
        "?actor=x",
        "?exclude_allergens=nuts",
    ]:
        assert shop.get("/api/restaurants" + query).status_code == 400


def test_cart_edits_and_safety(shop: httpx.Client, servers: tuple[str, str]):
    assert shop.get("/api/cart").status_code == 200
    assert shop.patch("/api/cart", json={}, headers={"origin": "null"}).status_code == 403
    for dish, c, code in [
        ("D9503", {}, "DIET_CONFLICT"),
        ("D9504", {}, "ALLERGEN_CONFLICT"),
        ("D9501", {"max_total": 130.25, "strict_under": True}, "BUDGET_EXCEEDED"),
        ("D9501", {"max_eta_minutes": 19}, "ETA_EXCEEDED"),
        ("D9501", {"max_spice_level": 3}, "SPICE_MISMATCH"),
        ("D9501", {"max_total": 130.251}, "INVALID_REQUEST"),
        ("D9501", {"min_spice_level": 3, "max_spice_level": 2}, "INVALID_REQUEST"),
    ]:
        assert edit(shop, dish, constraints=c)["code"] == code
    assert edit(shop, price=1)["code"] == "INVALID_REQUEST"
    assert edit(shop, operation="set")["code"] == "INVALID_REQUEST"
    assert edit(shop, quantity=True)["code"] == "INVALID_REQUEST"
    assert edit(shop, expected_version=0)["cart"]["total"] == 130.25
    assert edit(shop, "D9507")["code"] == "CART_RESTAURANT_MISMATCH"
    assert edit(shop, operation="set", quantity=2)["cart"]["total"] == 260.5
    swapped = edit(shop, "D9502", operation="swap", replace_dish_id="D9501")
    assert swapped["cart"]["total"] == 200
    assert shop.get(servers[0] + "/api/cart").json() == swapped
    assert shop.put("/api/profile", json={**PROFILE, "budget": 120}).status_code == 200
    assert shop.get("/api/cart").json()["cart"]["blockers"] == ["BUDGET_EXCEEDED"]
    assert edit(shop, "D9502", operation="remove")["cart"]["blockers"] == ["EMPTY"]


@pytest.mark.parametrize("first", [0, 1])
def test_shared_receipt(shop: httpx.Client, servers: tuple[str, str], first: int):
    data = {
        "request_id": "stable",
        "quantity": 1,
        "expected_version": 0,
        "dish_id": "D9501",
        "constraints": {
            "max_total": 500.0,
            "exclude_allergens": ["milk", "groundnut"],
            "min_spice_level": 2,
        },
    }
    a = shop.patch(servers[first] + "/api/cart", json=data)
    b = shop.patch(servers[1 - first] + "/api/cart", json=data)
    assert a.status_code == b.status_code == 200 and a.json() == b.json()
    assert edit(shop, request_id="stable", quantity=2)["code"] == "REQUEST_ID_CONFLICT"
    assert shop.get("/api/cart").json()["cart"]["version"] == 1


def test_integer_fields_reject_subtle_wire_fractions(shop: httpx.Client):
    for raw in [
        '{"dish_id":"D9501","quantity":1.00000000000000001}',
        '{"dish_id":"D9501","expected_version":1e-999}',
        '{"dish_id":"D9501","constraints":{"max_spice_level":3.99999999999999999}}',
    ]:
        response = shop.patch(
            "/api/cart", content=raw, headers={"content-type": "application/json"}
        )
        assert response.status_code == 400
    assert shop.get("/api/restaurants?quantity=1.00000000000000001").status_code == 400
    assert shop.get("/api/cart").json()["cart"]["version"] == 0


def test_aggregate_quantity_and_remaining_budget(shop: httpx.Client):
    assert shop.put("/api/profile", json={**PROFILE, "budget": 20000}).status_code == 200
    stored = edit(shop, quantity=99, constraints={"max_total": 12900})["cart"]
    assert stored["total"] == 12894.75
    assert edit(shop)["code"] == "QUANTITY_INVALID"
    assert shop.get("/api/restaurants/R001/menu").json()["dishes"] == []
    assert shop.get("/api/restaurants?query=cumin").json()["restaurants"] == []
    assert shop.get("/api/cart").json()["cart"] == stored


def test_failed_receipt_preserves_cart_and_retry_key(shop: httpx.Client, owner: Engine):
    before = edit(shop)
    swap = dict(dish_id="D9502", operation="swap", replace_dish_id="D9501", request_id="retry")
    with owner.begin() as db:
        db.execute(
            text("""create function twiggy.reject_receipt() returns trigger language plpgsql as $$
            begin raise exception 'fixture failure'; end $$;
            create trigger reject_receipt before insert on twiggy.cart_receipts
            for each row execute function twiggy.reject_receipt()""")
        )
    try:
        assert shop.patch("/api/cart", json=swap).status_code == 503
        assert shop.get("/api/cart").json() == before
    finally:
        with owner.begin() as db:
            db.execute(text("drop trigger reject_receipt on twiggy.cart_receipts"))
            db.execute(text("drop function twiggy.reject_receipt()"))
    assert shop.patch("/api/cart", json=swap).json()["cart"]["total"] == 100
    with owner.begin() as db:
        db.execute(text("update twiggy.dishes set price_paise=400000 where id='D9502'"))
    cart = shop.get("/api/cart").json()["cart"]
    assert cart["total"] == 4000 and cart["blockers"] == ["BUDGET_EXCEEDED"]


def test_unlimited_profile_preserves_existing_cart_cap(shop: httpx.Client):
    assert shop.put("/api/profile", json={**PROFILE, "budget": 200}).status_code == 200
    assert edit(shop, "D9501")["ok"]
    assert shop.put("/api/profile", json={**PROFILE, "budget": None}).status_code == 200
    assert shop.get("/api/cart").json()["cart"]["effective_constraints"]["max_total"] == 200
    assert edit(shop, "D9501")["code"] == "BUDGET_EXCEEDED"


def test_concurrent_version_guard(shop: httpx.Client):
    with ThreadPoolExecutor(2) as pool:
        writes = [pool.submit(edit, shop, expected_version=0) for _ in range(2)]
        result = [job.result() for job in writes]
    assert sorted(r.get("code", "OK") for r in result) == ["CART_CHANGED", "OK"]
    assert shop.get("/api/cart").json()["cart"]["version"] == 1


def test_private_import(owner: Engine, tmp_path: Path):
    if not os.getenv("CATALOGUE_DIR"):
        pytest.skip("needs original local files")
    from apps.api.seed import seed

    (tmp_path / "restaurants.json").write_text("[]")
    with pytest.raises(ValueError, match="checksum"):
        seed(owner, tmp_path)

    for _ in range(2):
        assert seed(owner, Path(os.environ["CATALOGUE_DIR"])) == (120, 3000)
    with owner.connect() as db:
        assert db.scalar(text("select count(*) from twiggy.dishes where spice_level=0")) == 430
        assert db.scalar(text("select count(*) from twiggy.restaurant_descriptions")) == 120
        assert db.scalar(text("select count(*) from twiggy.restaurants where not is_open")) == 9


def test_private_catalogue_in_all_cities(owner: Engine, client_for_catalogue: httpx.Client):
    c = client_for_catalogue
    seen: set[str] = set()
    for city in ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"]:
        assert (
            c.put(
                "/api/profile",
                json={**PROFILE, "city": city, "diet": "nonveg", "allergens": [], "budget": 20000},
            ).status_code
            == 200
        )
        path = "/api/restaurants?limit=50"
        actual = c.get(path)
        assert actual.status_code == 200
        with owner.connect() as db:
            expected = set(
                db.scalars(
                    text("select id from twiggy.restaurants where city=:city and is_open"),
                    {"city": city},
                )
            )
        assert {row["restaurant_id"] for row in actual.json()["restaurants"]} == expected
        for row in actual.json()["restaurants"]:
            assert "description" not in row
            seen.add(row["restaurant_id"])
    assert len(seen) == 111


@pytest.fixture
def client_for_catalogue(python_server: str) -> Iterator[httpx.Client]:
    if not os.getenv("CATALOGUE_DIR"):
        pytest.skip("needs original local files")
    with httpx.Client(
        base_url=python_server, headers={"Origin": ORIGIN}, trust_env=False, timeout=20
    ) as c:
        assert (
            c.post(
                "/api/auth/signup",
                json={
                    "email": f"private-{uuid4()}@twiggy.example",
                    "password": "Synthetic password 2026!",
                },
            ).status_code
            == 200
        )
        yield c
