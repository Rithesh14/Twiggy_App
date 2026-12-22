"""Opt-in, owner-only recommendations derived from delivered order lines."""

from uuid import UUID

from sqlalchemy import Connection, Engine, func, select, text, update
from sqlalchemy.dialects.postgresql import insert

from ..auth import Denied
from ..commerce.wire import Data
from .identity import bind_actor
from .schema import memory, threads


def configure(engine: Engine, actor: UUID, action: str) -> Data:
    with engine.begin() as db:
        bind_actor(db, actor)
        if action != "read":
            fields: Data = {}
            if action in {"clear", "disable"}:
                fields["cleared_at"] = func.clock_timestamp()
            if action != "clear":
                fields["enabled"] = action == "enable"
            db.execute(
                insert(memory)
                .values(user_id=actor, **{"enabled": False, **fields})
                .on_conflict_do_update(index_elements=[memory.c.user_id], set_=fields)
            )
            if action != "enable":
                thread = (
                    db.execute(
                        select(threads, func.clock_timestamp().label("now"))
                        .where(threads.c.user_id == actor)
                        .with_for_update()
                    )
                    .mappings()
                    .one_or_none()
                )
                if thread and thread["active"]:
                    if thread["lease_until"] > thread["now"]:
                        raise Denied(409, "REFRESH_CHAT")
                    # Disallow a late write from the expired turn after consent is withdrawn.
                    db.execute(
                        update(threads)
                        .where(threads.c.user_id == actor)
                        .values(active=None, lease_until=None)
                    )
                if thread and thread["data"].get("filters", {}).get("prefer_usual"):
                    db.execute(
                        update(threads)
                        .where(threads.c.user_id == actor)
                        .values(
                            revision=threads.c.revision + 1,
                            data={
                                **thread["data"],
                                "filters": {},
                                "pool": [],
                                "options": [],
                                "has_more": False,
                                "card": None,
                                "reply": "History suggestions cleared.",
                            },
                        )
                    )
        return {
            "enabled": bool(db.scalar(select(memory.c.enabled).where(memory.c.user_id == actor)))
        }


def favourites(db: Connection, actor: UUID) -> dict[str, tuple[int, int]] | None:
    setting = (
        db.execute(select(memory).where(memory.c.user_id == actor).with_for_update(read=True))
        .mappings()
        .one_or_none()
    )
    if not setting or not setting["enabled"]:
        return None
    rows = db.execute(
        text("""with recent as (
        select id,row_number() over (order by updated_at desc,id) as seq
        from twiggy.orders where user_id=:actor and status='DELIVERED'
        and updated_at>coalesce(cast(:cutoff as timestamptz),'-infinity'::timestamptz)
        order by updated_at desc,id limit 5)
        select dish_id,count(*) as frequency,min(seq) as last_seen from recent
        join twiggy.order_items on order_id=id where user_id=:actor group by dish_id"""),
        {"actor": actor, "cutoff": setting["cleared_at"]},
    )
    return {r.dish_id: (r.frequency, r.last_seen) for r in rows}
