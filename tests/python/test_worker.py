"""This suite deliberately starts only Python. No tracking call can advance the fixture."""

import sys
import time
from contextlib import ExitStack
from uuid import uuid4

import pytest
from conftest import serve
from sqlalchemy import Engine, text


@pytest.mark.integration
def test_worker_catches_up_when_api_restarts(owner: Engine):
    ids = {"user": uuid4(), "order": uuid4(), "family": uuid4(), "cart": uuid4()}
    with owner.begin() as db:
        db.execute(text("insert into twiggy.users(id,kind) values(:user,'web')"), ids)
        db.execute(
            text("""insert into twiggy.orders
          (user_id,id,family,cart_id,revision,restaurant_id,total_paise,fees_paise,eta_minutes,
          destination,constraints,status,placed_at,updated_at,next_due_at)
          values(:user,:order,:family,:cart,1,'R001',15000,0,25,'{}','{}','PLACED',
          now()-interval '160 seconds',now()-interval '160 seconds',now()-interval '145 seconds')"""),
            ids,
        )
        db.execute(
            text("""insert into twiggy.order_events(user_id,order_id,seq,status,at)
          select user_id,id,1,'PLACED',placed_at from twiggy.orders where id=:order"""),
            ids,
        )
    try:
        # Two independent API workers must not duplicate any overdue transition.
        with ExitStack() as servers:
            with owner.begin() as locked:
                locked.execute(text("select id from twiggy.orders where id=:order for update"), ids)
                for _ in range(2):
                    servers.enter_context(
                        serve(
                            [sys.executable, "-m", "apps.api"],
                            extra_env={"TWIGGY_CLOCK_IST": "02:00"},
                        )
                    )
                assert (
                    locked.scalar(text("select status from twiggy.orders where id=:order"), ids)
                    == "PLACED"
                )
            deadline = time.monotonic() + 4
            status = None
            while time.monotonic() < deadline:
                with owner.connect() as db:
                    status = db.scalar(
                        text("select status from twiggy.orders where id=:order"), ids
                    )
                if status == "DELIVERED":
                    break
                time.sleep(0.15)
            assert status == "DELIVERED"
            with owner.connect() as db:
                events = db.scalars(
                    text("""select extract(epoch from e.at-o.placed_at)::int
                  from twiggy.order_events e join twiggy.orders o on e.order_id=o.id
                  where o.id=:order order by e.seq"""),
                    ids,
                ).all()
                assert list(events) == [0, 15, 45, 90, 150]
    finally:
        with owner.begin() as db:
            db.execute(text("delete from twiggy.users where id=:user"), ids)
