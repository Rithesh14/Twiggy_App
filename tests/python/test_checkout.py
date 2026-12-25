import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import pytest
from conftest import PROFILE, edit
from sqlalchemy import Engine, text

from apps.api.db.identity import digest

pytestmark = pytest.mark.integration


def post(c: httpx.Client, action: str, **fields: Any) -> dict[str, Any]:
    return c.post("/api/orders/" + action, json=fields).json()


def preview(c: httpx.Client, dish: str = "D9501") -> str:
    assert edit(c, dish)["ok"]
    result = post(c, "preview")
    assert result.get("ok")
    return result["confirmation_id"]


def test_threshold_and_rotation(shop: httpx.Client, owner: Engine):
    assert edit(shop, "D9506")["cart"]["total"] == 2000.01
    assert post(shop, "preview", expected_version=0)["code"] == "CART_CHANGED"
    assert post(shop, "preview", constraints={"max_total": 2000})["code"] == "BUDGET_EXCEEDED"
    q = post(shop, "preview")
    assert q["requires_second_confirmation"] and q["cart"]["total"] == 2000.01
    assert (
        post(shop, "place", confirmation_id=q["confirmation_id"], approved=True)["code"]
        == "INVALID_REQUEST"
    )
    first = post(shop, "place", confirmation_id=q["confirmation_id"], request_id="first")
    assert first["code"] == "RECONFIRM_REQUIRED" and not first["ok"]
    assert (
        first["expires_at"] == q["expires_at"] and first["confirmation_id"] != q["confirmation_id"]
    )
    assert (
        post(shop, "place", confirmation_id=q["confirmation_id"])["code"] == "CONFIRMATION_INVALID"
    )
    assert (
        post(shop, "place", confirmation_id=first["confirmation_id"], request_id="first")["code"]
        == "REQUEST_ID_CONFLICT"
    )
    with owner.connect() as db:
        assert (
            db.scalar(
                text("select count(*) from twiggy.orders where cart_id=:id"),
                {"id": q["cart"]["cart_id"]},
            )
            == 0
        )
    placed = post(shop, "place", confirmation_id=first["confirmation_id"], request_id="second")
    assert placed["order"]["status"] == "PLACED"
    assert post(shop, "track", order_id="request:first")["code"] == "NOT_FOUND"
    assert post(shop, "track", order_id="request:second")["order"] == placed["order"]
    assert shop.get("/api/cart").json()["cart"]["version"] == 2
    oid = placed["order"]["order_id"]
    assert post(shop, "cancel", order_id="request:second")["code"] == "NOT_FOUND"
    for _ in range(2):
        assert post(shop, "cancel", order_id=oid)["order"]["status"] == "CANCELLED"
    assert [e["status"] for e in post(shop, "track", order_id=oid)["events"]] == [
        "PLACED",
        "CANCELLED",
    ]


@pytest.mark.parametrize("first", [0, 1])
@pytest.mark.parametrize("latitude", [12.9, 0.000001])
def test_cross_process_quote(
    shop: httpx.Client, servers: tuple[str, str], first: int, latitude: float
):
    assert (
        shop.put(
            "/api/profile", json={**PROFILE, "latitude": latitude, "address": "Unit 7 • Main Road"}
        ).status_code
        == 200
    )
    assert edit(shop, "D9505")["ok"]
    q = shop.post(
        servers[first] + "/api/orders/preview",
        json={"constraints": {"min_spice_level": 4, "max_total": 2000}},
    ).json()
    assert q.get("ok") and q["requires_second_confirmation"] is False
    result = shop.post(
        servers[1 - first] + "/api/orders/place",
        json={"confirmation_id": q["confirmation_id"], "request_id": "key"},
    ).json()
    assert result.get("ok"), result.get("code")
    assert result["order"]["total"] == 2000
    assert post(shop, "track", order_id="request:key")["order"] == result["order"]


def test_simultaneous_placement(shop: httpx.Client, owner: Engine):
    token = preview(shop)
    with ThreadPoolExecutor(4) as pool:
        results = [pool.submit(post, shop, "place", confirmation_id=token) for _ in range(4)]
        replies = [r.result() for r in results]
    assert sorted(r.get("code", "OK") for r in replies) == ["CONFIRMATION_INVALID"] * 3 + ["OK"]
    order = next(r["order"] for r in replies if r["ok"])
    with owner.connect() as db:
        assert (
            db.scalar(
                text("select count(*) from twiggy.order_items where order_id=:id"),
                {"id": order["order_id"]},
            )
            == 1
        )


def test_stale_cannot_revive_and_expiry_after_wait(shop: httpx.Client, owner: Engine):
    old = preview(shop)
    with owner.begin() as db:
        db.execute(text("update twiggy.dishes set name='Changed' where id='D9501'"))
    assert post(shop, "place", confirmation_id=old)["code"] == "QUOTE_STALE"
    with owner.begin() as db:
        db.execute(text("update twiggy.dishes set name='Test cumin' where id='D9501'"))
    assert post(shop, "place", confirmation_id=old)["code"] == "CONFIRMATION_INVALID"
    token = post(shop, "preview")["confirmation_id"]
    with ThreadPoolExecutor(1) as pool:
        with owner.begin() as db:
            db.execute(
                text(
                    "update twiggy.quotes set expires_at=clock_timestamp()+interval '350 milliseconds' where digest=:digest"
                ),
                {"digest": digest(token)},
            )
            job = pool.submit(post, shop, "place", confirmation_id=token)
            time.sleep(0.5)
            assert not job.done()
        assert job.result()["code"] == "CONFIRMATION_EXPIRED"


def test_late_failure_rolls_back_entire_placement(shop: httpx.Client, owner: Engine):
    token = preview(shop)
    before = shop.get("/api/cart").json()
    with owner.begin() as db:
        db.execute(
            text("""create function twiggy.reject_py_attempt() returns trigger language plpgsql as $$
            begin raise exception 'fixture failure'; end $$;
            create trigger reject_py_attempt before insert on twiggy.placement_attempts
            for each row execute function twiggy.reject_py_attempt()""")
        )
    try:
        assert post(shop, "place", confirmation_id=token) == {"error": "SERVICE_UNAVAILABLE"}
        assert shop.get("/api/cart").json() == before
        with owner.connect() as db:
            assert (
                db.scalar(
                    text("select count(*) from twiggy.orders where cart_id=:id"),
                    {"id": before["cart"]["cart_id"]},
                )
                == 0
            )
    finally:
        with owner.begin() as db:
            db.execute(
                text(
                    "drop trigger reject_py_attempt on twiggy.placement_attempts;drop function twiggy.reject_py_attempt()"
                )
            )
    assert post(shop, "place", confirmation_id=token)["ok"]


def test_catch_up_before_cancel(shop: httpx.Client, owner: Engine):
    token = preview(shop)
    oid = post(shop, "place", confirmation_id=token)["order"]["order_id"]
    with owner.begin() as db:
        db.execute(
            text("""update twiggy.orders set placed_at=now()-interval '160 seconds',
            next_due_at=now()-interval '145 seconds' where id=:id"""),
            {"id": oid},
        )
        db.execute(
            text(
                "update twiggy.order_events set at=now()-interval '160 seconds' where order_id=:id and seq=1"
            ),
            {"id": oid},
        )
    assert post(shop, "cancel", order_id=oid)["code"] == "TOO_LATE_TO_CANCEL"
    result = post(shop, "track", order_id=oid)
    assert result["order"]["eta_minutes"] == 0
    assert [e["status"] for e in result["events"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]


def test_unlimited_budget_still_enforces_request_cap_and_two_step(shop: httpx.Client):
    assert shop.put("/api/profile", json={**PROFILE, "budget": None}).status_code == 200
    added = edit(shop, "D9506")
    assert added["ok"] and added["cart"]["total"] == 2000.01
    assert "max_total" not in added["cart"]["effective_constraints"]
    assert post(shop, "preview", constraints={"max_total": 2000})["code"] == "BUDGET_EXCEEDED"
    q = post(shop, "preview")
    assert q["ok"] and q["requires_second_confirmation"] is True
    first = post(shop, "place", confirmation_id=q["confirmation_id"], request_id="u1")
    assert first["code"] == "RECONFIRM_REQUIRED" and not first["ok"]
    placed = post(shop, "place", confirmation_id=first["confirmation_id"], request_id="u2")
    assert placed["ok"] and placed["order"]["status"] == "PLACED"
