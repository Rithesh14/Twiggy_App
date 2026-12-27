"""Closing time is sampled after real lock contention on the disposable database."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import Engine, text
from test_checkout import post
from test_checkout_races import run, user, wait_for_blocked
from test_checkout_races import service as service
from test_genie import turn
from test_shared_sync import start

from apps.api.service import Commerce

pytestmark = pytest.mark.integration


def test_shared_edit_after_profile_wait(shop: httpx.Client, owner: Engine, service: Commerce):
    actor = user(shop, owner)
    cart = start(shop)["cart"]
    args = dict(cart_id=cart["cart_id"], dish_id="D9501", expected_version=cart["version"])
    with ThreadPoolExecutor(1) as pool:
        with owner.begin() as db:
            db.execute(
                text("select user_id from twiggy.profiles where user_id=:id for update"),
                {"id": actor},
            )
            job = pool.submit(run, service, actor, "add_to_cart", args)
            wait_for_blocked(db)
            service.clock = "02:00"
        assert job.result().get("code") == "RESTAURANT_CLOSED"
    assert service.run(actor, "view_cart", {"cart_id": cart["cart_id"]})["cart"]["items"] == []


@pytest.mark.parametrize("shared", [False, True])
def test_concurrent_source_closure_prevents_add(
    shop: httpx.Client, owner: Engine, service: Commerce, shared: bool
):
    actor = user(shop, owner)
    cart = start(shop)["cart"] if shared else shop.get("/api/cart").json()["cart"]
    args = dict(cart_id=cart["cart_id"], dish_id="D9501", expected_version=cart["version"])
    try:
        with ThreadPoolExecutor(1) as pool:
            with owner.begin() as db:
                db.execute(text("update twiggy.restaurants set is_open=false where id='R001'"))
                job = pool.submit(run, service, actor, "add_to_cart", args)
                wait_for_blocked(db)
            assert job.result().get("code") == "RESTAURANT_CLOSED"
    finally:
        with owner.begin() as db:
            db.execute(text("update twiggy.restaurants set is_open=true where id='R001'"))


@pytest.mark.parametrize("request_text", ["hi", "track"])
def test_terminal_receipt_survives_next_turn(shop: httpx.Client, owner: Engine, request_text: str):
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    review = turn(shop, "checkout")
    placed = turn(shop, "yes", review)
    oid = placed["order"]["order_id"]
    eta = placed["order"]["eta_minutes"]
    with owner.begin() as db:
        db.execute(
            text(
                "update twiggy.orders set placed_at=now()-interval '160 seconds',next_due_at=now()-interval '145 seconds' where id=:id"
            ),
            {"id": oid},
        )
        db.execute(
            text(
                "update twiggy.order_events set at=now()-interval '160 seconds' where order_id=:id and seq=1"
            ),
            {"id": oid},
        )
    assert post(shop, "track", order_id=oid)["order"]["status"] == "DELIVERED"
    refreshed = turn(shop, "hi" if request_text == "hi" else f"track {oid}")
    assert refreshed["orders"][oid]["status"] == "DELIVERED"
    assert refreshed["orders"][oid]["eta_minutes"] == 0
    assert refreshed["order"]["status"] == "DELIVERED"
    with owner.connect() as db:
        receipt = db.execute(
            text("select constraints->'delivery' from twiggy.orders where id=:id"), {"id": oid}
        ).scalar_one()
        assert receipt["prep_minutes"] == 20 and receipt["travel_minutes"] + 20 == eta
        assert receipt["eta_minutes"] == eta


def test_estimate_is_private_and_frozen(shop: httpx.Client, owner: Engine):
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    assert shop.patch("/api/cart", json={"dish_id": "D9502", "quantity": 3}).is_success
    review = post(shop, "preview")
    order = post(shop, "place", confirmation_id=review["confirmation_id"])["order"]
    oid = order["order_id"]
    path = f"/api/orders/{oid}/estimate"
    eta = order["eta_minutes"]
    expected = {"eta_minutes": eta, "prep_minutes": 20, "travel_minutes": eta - 20}
    assert shop.get(path).json() == expected
    with httpx.Client(base_url=shop.base_url, headers=shop.headers, trust_env=False) as other:
        assert other.get(path).status_code == 401
        assert other.post(
            "/api/auth/signup",
            json={"email": f"local-{uuid4()}@twiggy.example", "password": "Local fixtures 2026!"},
        ).is_success
        assert other.get(path).status_code == 404
    assert post(shop, "cancel", order_id=oid)["order"]["eta_minutes"] is None
    with owner.begin() as db:
        db.execute(text("update twiggy.dishes set prep_minutes=31 where id='D9501'"))
    assert shop.get(path).json() == expected
    with owner.begin() as db:
        db.execute(
            text("update twiggy.orders set constraints=constraints-'delivery' where id=:id"),
            {"id": oid},
        )
    assert shop.get(path).json() == {"eta_minutes": eta}


def test_preview_waits_past_close(shop: httpx.Client, owner: Engine, service: Commerce):
    actor = user(shop, owner)
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    assert post(shop, "preview")["ok"]
    with ThreadPoolExecutor(1) as pool:
        with owner.begin() as db:
            db.execute(
                text("select family from twiggy.quotes where user_id=:id for update"), {"id": actor}
            )
            job = pool.submit(run, service, actor, "preview_order", {})
            wait_for_blocked(db)
            service.clock = "02:00"
        assert job.result().get("code") == "RESTAURANT_CLOSED"


def test_cancel_after_blocked_transition(shop: httpx.Client, owner: Engine, service: Commerce):
    actor = user(shop, owner)
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    q = post(shop, "preview")
    oid = post(shop, "place", confirmation_id=q["confirmation_id"])["order"]["order_id"]
    with ThreadPoolExecutor(1) as pool:
        with owner.begin() as db:
            db.execute(text("select id from twiggy.orders where id=:id for update"), {"id": oid})
            job = pool.submit(run, service, actor, "cancel_order", {"order_id": oid})
            wait_for_blocked(db)
            db.execute(
                text(
                    "update twiggy.orders set placed_at=now()-interval '45 seconds',next_due_at=now()-interval '30 seconds' where id=:id"
                ),
                {"id": oid},
            )
            db.execute(
                text(
                    "update twiggy.order_events set at=now()-interval '45 seconds' where order_id=:id"
                ),
                {"id": oid},
            )
        assert job.result().get("code") == "TOO_LATE_TO_CANCEL"
    assert [e["status"] for e in post(shop, "track", order_id=oid)["events"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
    ]
