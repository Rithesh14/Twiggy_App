"""Closing time is sampled after real lock contention on the disposable database."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import RUNTIME
from sqlalchemy import Connection, Engine, text
from test_checkout import post
from test_shared_sync import start

from apps.api.commerce.wire import Data, Denial
from apps.api.db.connection import runtime_engine
from apps.api.service import Commerce

pytestmark = pytest.mark.integration


@pytest.fixture
def service() -> Iterator[Commerce]:
    engine = runtime_engine(RUNTIME)
    try:
        yield Commerce(engine, "19:00")
    finally:
        engine.dispose()


def wait_for_blocked(db: Connection) -> None:
    deadline = monotonic() + 4
    while monotonic() < deadline:
        db.execute(text("select pg_stat_clear_snapshot()"))
        if db.scalar(
            text(
                "select exists(select from pg_stat_activity where pg_backend_pid() = any(pg_blocking_pids(pid)))"
            )
        ):
            return
        sleep(0.02)
    pytest.fail("No competing transaction waited on the fixture lock")


def run(service: Commerce, actor: UUID, name: str, args: Data) -> Data:
    try:
        return service.run(actor, name, args)
    except Denial as e:
        return {"code": e.code}


def user(shop: httpx.Client, owner: Engine) -> UUID:
    key = shop.get("/api/cart").json()["cart"]["cart_id"]
    with owner.connect() as db:
        return db.execute(
            text("select user_id from twiggy.carts where cart_id=:key"), {"key": key}
        ).scalar_one()


@pytest.mark.parametrize("shared", [False, True])
@pytest.mark.parametrize("stage", ["single", "rotate", "second", "late"])
def test_no_approval_can_cross_close(
    shop: httpx.Client, owner: Engine, service: Commerce, shared: bool, stage: str
):
    actor = user(shop, owner)
    cart = start(shop)["cart"] if shared else shop.get("/api/cart").json()["cart"]
    dish = "D9506" if stage in {"rotate", "second"} else "D9501"
    updated = shop.patch(
        "/api/cart",
        json=dict(cart_id=cart["cart_id"], expected_version=cart["version"], dish_id=dish),
    ).json()["cart"]
    q = post(shop, "preview", cart_id=cart["cart_id"], expected_version=updated["version"])
    if stage == "second":
        q = post(shop, "place", confirmation_id=q["confirmation_id"])
        assert q["code"] == "RECONFIRM_REQUIRED"
    key = str(uuid4())
    args = dict(confirmation_id=q["confirmation_id"], request_id=key)
    with ThreadPoolExecutor(1) as pool:
        with owner.begin() as db:
            if stage == "late":
                db.execute(text("lock table twiggy.placement_attempts in share mode"))
            else:
                db.execute(
                    text("select family from twiggy.quotes where user_id=:uid for update"),
                    {"uid": actor},
                )
            job = pool.submit(run, service, actor, "place_order", args)
            wait_for_blocked(db)
            service.clock = "02:00"
        assert job.result().get("code") == "QUOTE_STALE"
    assert post(shop, "place", **args)["code"] == "CONFIRMATION_INVALID"
    assert (
        service.run(actor, "view_cart", {"cart_id": cart["cart_id"]})["cart"]["items"]
        == updated["items"]
    )
    with owner.connect() as db:
        for table in ("orders", "quotes", "order_events", "order_items"):
            assert not db.scalar(
                text(f"select count(*) from twiggy.{table} where user_id=:id"), {"id": actor}
            )
        assert db.scalar(
            text("select count(*) from twiggy.placement_attempts where user_id=:id"), {"id": actor}
        ) == int(stage == "second")


def test_publication_wait_does_not_consume_cancellation_window(
    shop: httpx.Client, owner: Engine, service: Commerce
):
    actor = user(shop, owner)
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    q = post(shop, "preview")
    with ThreadPoolExecutor(1) as pool:
        with owner.begin() as db:
            db.execute(
                text("select pg_advisory_xact_lock(hashtextextended(:uid,5))"), {"uid": str(actor)}
            )
            job = pool.submit(
                run, service, actor, "place_order", {"confirmation_id": q["confirmation_id"]}
            )
            wait_for_blocked(db)
            before_release = db.execute(
                text("select date_trunc('milliseconds',clock_timestamp())")
            ).scalar_one()
        oid = job.result()["order"]["order_id"]
    with owner.connect() as db:
        placed = db.execute(
            text("select placed_at from twiggy.orders where id=:oid"), {"oid": oid}
        ).scalar_one()
    assert placed >= before_release
    service.clock = "02:00"
    assert service.run(actor, "cancel_order", {"order_id": oid})["order"]["status"] == "CANCELLED"


def test_expiry_during_final_write_rolls_back(shop: httpx.Client, owner: Engine, service: Commerce):
    actor = user(shop, owner)
    assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
    args = {"confirmation_id": post(shop, "preview")["confirmation_id"]}
    with owner.begin() as db:
        db.execute(
            text(
                "update twiggy.quotes set expires_at=clock_timestamp()+interval '1 second' where user_id=:uid"
            ),
            {"uid": actor},
        )
    with ThreadPoolExecutor(1) as pool:
        with owner.begin() as db:
            db.execute(text("lock table twiggy.placement_attempts in share mode"))
            job = pool.submit(run, service, actor, "place_order", args)
            wait_for_blocked(db)
            db.execute(
                text(
                    "select pg_sleep(greatest(0,extract(epoch from expires_at-clock_timestamp()))) from twiggy.quotes where user_id=:uid"
                ),
                {"uid": actor},
            )
        assert job.result().get("code") == "CONFIRMATION_EXPIRED"
    assert post(shop, "place", **args)["code"] == "CONFIRMATION_INVALID"
    assert shop.get("/api/cart").json()["cart"]["items"]
    with owner.connect() as db:
        assert not db.scalar(
            text("select exists(select from twiggy.orders where user_id=:uid)"), {"uid": actor}
        )
        assert not db.scalar(
            text(
                "select exists(select from twiggy.genie_events where user_id=:uid and kind='order')"
            ),
            {"uid": actor},
        )
