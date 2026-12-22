"""Group refresh and privacy checks against loopback-only accounts."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest
from conftest import ORIGIN, PROFILE
from test_extras import action

pytestmark = pytest.mark.integration


@pytest.fixture
def guest(shop: httpx.Client) -> Iterator[httpx.Client]:
    with httpx.Client(
        base_url=shop.base_url, headers={"Origin": ORIGIN}, trust_env=False
    ) as client:
        assert client.post(
            "/api/auth/signup",
            json={
                "email": f"group-{uuid4()}@twiggy.example",
                "password": "Local fixture password 2026!",
            },
        ).is_success
        assert client.put("/api/profile", json={**PROFILE, "allergens": []}).is_success
        yield client


def start(shop: httpx.Client):
    return action(shop, "create", restaurant_id="R001", limit=3000).raise_for_status().json()


def test_shared_receipt_across_retries(shop: httpx.Client, guest: httpx.Client):
    room = start(shop)
    join = action(guest, "join", invite=room["invite"], limit=500, consent=True).json()
    args = dict(
        cart_id=room["cart_id"],
        expected_version=join["cart"]["version"],
        dish_id="D9501",
        request_id=str(uuid4()),
    )
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(guest.patch, "/api/cart", json=args) for _ in range(2)]
        results = [job.result() for job in jobs]
    assert [r.status_code for r in results] == [200, 200]
    assert results[0].json() == results[1].json()
    cart = results[0].json()["cart"]
    assert cart["total"] == 130.25
    changed = guest.patch("/api/cart", json={**args, "expected_version": cart["version"]})
    assert changed.json()["code"] == "REQUEST_ID_CONFLICT"
    assert action(
        shop, "revoke", cart_id=room["cart_id"], seat=join["seat"], expected_version=cart["version"]
    ).is_success
    assert guest.patch("/api/cart", json=args).status_code == 404
    assert action(guest, "read", cart_id=room["cart_id"]).status_code == 404


def test_profile_change_retires_review_and_persists_rules(shop: httpx.Client, guest: httpx.Client):
    room = start(shop)
    key = room["cart_id"]
    join = action(guest, "join", invite=room["invite"], limit=500, consent=True).json()
    cart = shop.patch(
        "/api/cart",
        json=dict(cart_id=key, dish_id="D9501", expected_version=join["cart"]["version"]),
    ).json()["cart"]
    v = cart["version"]
    quote = shop.post("/api/orders/preview", json=dict(cart_id=key, expected_version=v)).json()[
        "confirmation_id"
    ]
    assert guest.put("/api/profile", json={**PROFILE, "allergens": ["peanut"]}).is_success
    updated = action(shop, "read", cart_id=key).json()["cart"]
    assert updated["version"] > v
    assert action(shop, "close", cart_id=key, expected_version=v).status_code == 409
    assert not shop.post("/api/orders/place", json={"confirmation_id": quote}).is_success
    assert action(guest, "leave", cart_id=key, expected_version=updated["version"]).is_success
    rules = action(shop, "read", cart_id=key).json()["cart"]["effective_constraints"]
    assert set(rules["exclude_allergens"]) == {"dairy", "peanut"}
    assert rules["max_total"] == 3000


def test_same_version_new_approval_supersedes_old(shop: httpx.Client):
    room = start(shop)
    key = room["cart_id"]
    body = dict(cart_id=key, dish_id="D9501", expected_version=room["cart"]["version"])
    assert not shop.patch("/api/cart", json={**body, "operation": "set", "quantity": 1}).is_success
    cart = shop.patch("/api/cart", json=body).json()["cart"]
    assert shop.post("/api/orders/preview", json={"cart_id": key}).status_code == 409

    def preview():
        return shop.post(
            "/api/orders/preview", json=dict(cart_id=key, expected_version=cart["version"])
        ).json()["confirmation_id"]

    token = preview()

    def active():
        check = action(shop, "read", cart_id=key, review=token)
        assert token not in check.text
        return check.json()["review_active"]

    assert active()
    assert preview() != token
    assert not active()
    assert not shop.post("/api/orders/place", json={"confirmation_id": token}).is_success


def test_membership_stream_is_private(shop: httpx.Client, guest: httpx.Client):
    room = start(shop)
    joined = action(guest, "join", invite=room["invite"], limit=500, consent=True).json()
    with guest.stream("GET", "/api/events?groups=1", timeout=4) as response:
        lines = response.iter_lines()
        assert next(lines).startswith("retry:")
        assert next(x for x in lines if x.startswith("event:")) == "event: groups"
        assert next(lines) == "data: {}"
        assert action(
            shop,
            "revoke",
            cart_id=room["cart_id"],
            seat=joined["seat"],
            expected_version=joined["cart"]["version"],
        ).is_success
        assert next(x for x in lines if x.startswith("event:")) == "event: groups"
        assert next(lines) == "data: {}"
        assert not action(guest, "read", cart_id=room["cart_id"]).is_success
        assert not action(guest, "list").json()["groups"]


def test_ambiguous_consent_and_cross_origin(shop: httpx.Client):
    raw = '{"action":"disable","action":"enable"}'
    assert (
        shop.put(
            "/api/memory", content=raw, headers={"content-type": "application/json"}
        ).status_code
        == 400
    )
    assert not shop.get("/api/memory").json()["enabled"]
    assert (
        shop.post("/api/groups", json={"action": "list"}, headers={"Origin": "null"}).status_code
        == 403
    )
    assert shop.get("/api/events?groups=1", headers={"Origin": "null"}).status_code == 403
    assert shop.post("/api/groups", json={"action": "list", "limit": 20}).status_code == 400
    assert shop.get("/api/memory").headers["cache-control"] == "no-store"


def test_request_id_collision_across_baskets(shop: httpx.Client):
    room = start(shop)
    args = dict(dish_id="D9501", request_id=str(uuid4()))
    grouped = dict(**args, cart_id=room["cart_id"], expected_version=room["cart"]["version"])
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(shop.patch, "/api/cart", json=q) for q in [args, grouped]]
        results = [job.result() for job in jobs]
    assert sorted(r.status_code for r in results) == [200, 409]
    assert next(r for r in results if r.status_code == 409).json()["code"] == "REQUEST_ID_CONFLICT"
    personal = shop.get("/api/cart").json()["cart"]["total"]
    group = action(shop, "read", cart_id=room["cart_id"]).json()["cart"]["total"]
    assert personal + group == 130.25


def test_ambiguous_input_rejected(shop: httpx.Client):
    headers = [("content-type", "application/json"), ("content-type", "application/json")]
    assert (
        shop.put("/api/memory", content='{"action":"enable"}', headers=headers).status_code == 415
    )
    assert shop.get("/api/events?groups=1&groups=1").status_code == 400
    response = shop.get("/api/memory")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
