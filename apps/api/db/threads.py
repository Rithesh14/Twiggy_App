"""Private conversation state, turn leases and an owner-filtered replay cursor."""

from typing import Any
from uuid import UUID

from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.dialects.postgresql import insert

from ..auth import Denied
from .identity import bind_actor
from .schema import events, quotes, shared, threads, turns

type Data = dict[str, Any]


class Threads:
    def __init__(self, engine: Engine):
        self.engine = engine

    def group_state(self, actor: UUID) -> object:
        """Private comparison only. The client receives an empty refresh signal."""
        with self.engine.begin() as db:
            bind_actor(db, actor)
            versions = db.execute(
                select(shared.c.cart_id, shared.c.revision)
                .where(~shared.c.closed, shared.c.members.op("?")(str(actor)))
                .order_by(shared.c.cart_id)
            ).all()
            active = (
                db.execute(
                    select(quotes.c.family, quotes.c.stage).where(
                        quotes.c.user_id == actor, quotes.c.expires_at > func.clock_timestamp()
                    )
                ).first()
                if versions
                else None
            )
            return versions, active

    def snapshot(self, actor: UUID) -> tuple[Data, int]:
        with self.engine.begin() as db:
            bind_actor(db, actor)
            cursor = db.scalar(select(func.max(events.c.id)).where(events.c.user_id == actor))
            row = (
                db.execute(
                    select(threads, func.clock_timestamp().label("now")).where(
                        threads.c.user_id == actor
                    )
                )
                .mappings()
                .one_or_none()
            )
            if not row:
                return {"revision": 0}, cursor or 0
            if row["active"] and row["lease_until"] > row["now"]:
                raise Denied(409, "REFRESH_CHAT")
            return {**row["data"], "revision": row["revision"]}, cursor or 0

    def begin(self, actor: UUID, turn: UUID, revision: int) -> Data:
        with self.engine.begin() as db:
            bind_actor(db, actor)
            db.execute(
                insert(threads).values(user_id=actor, revision=0, data={}).on_conflict_do_nothing()
            )
            row = (
                db.execute(
                    select(threads, func.clock_timestamp().label("now"))
                    .where(threads.c.user_id == actor)
                    .with_for_update()
                )
                .mappings()
                .one()
            )
            if row["revision"] != revision or (row["active"] and row["lease_until"] > row["now"]):
                raise Denied(409, "REFRESH_CHAT")
            if (
                db.scalar(
                    insert(turns)
                    .values(user_id=actor, turn_id=turn)
                    .on_conflict_do_nothing()
                    .returning(turns.c.turn_id)
                )
                is None
            ):
                raise Denied(409, "DUPLICATE_TURN")
            state: Data = {**row["data"], "revision": revision}
            # A dropped connection must never leave the old review actionable.
            db.execute(
                update(threads)
                .where(threads.c.user_id == actor)
                .values(
                    active=turn,
                    lease_until=text("clock_timestamp()+interval '45 seconds'"),
                    data={**state, "card": None},
                )
            )
            return state

    def release(self, actor: UUID, turn: UUID) -> None:
        """Drop only this lease. Retain the last durable data, including uncertain checkout."""
        with self.engine.begin() as db:
            bind_actor(db, actor)
            db.execute(text("select set_config('twiggy.turn_id',:turn,true)"), {"turn": str(turn)})
            db.execute(
                update(threads)
                .where(threads.c.user_id == actor, threads.c.active == turn)
                .values(active=None, lease_until=None, revision=threads.c.revision + 1)
            )

    def save(self, actor: UUID, turn: UUID, data: Data, final: bool) -> None:
        with self.engine.begin() as db:
            bind_actor(db, actor)
            db.execute(text("select set_config('twiggy.turn_id',:turn,true)"), {"turn": str(turn)})
            fields: Data = {"data": data}
            if final:
                fields.update(active=None, lease_until=None, revision=threads.c.revision + 1)
            db.execute(
                update(threads)
                .where(threads.c.user_id == actor, threads.c.active == turn)
                .values(**fields)
                .returning(threads.c.user_id)
            ).one()

    def changes(self, actor: UUID, after: int) -> list[Data]:
        with self.engine.begin() as db:
            bind_actor(db, actor)
            rows = db.execute(
                select(events)
                .where(events.c.user_id == actor, events.c.id > after)
                .order_by(events.c.id)
                .limit(64)
            ).mappings()
            return [{"id": row["id"], "kind": row["kind"], **row["payload"]} for row in rows]

    def order_statuses(self, actor: UUID) -> dict[str, str]:
        """Latest order status per order_id from the owner's committed genie_events feed."""
        with self.engine.begin() as db:
            bind_actor(db, actor)
            rows = db.execute(
                select(events.c.payload)
                .where(events.c.user_id == actor, events.c.kind == "order")
                .order_by(events.c.id)
            ).scalars()
            statuses: dict[str, str] = {}
            for payload in rows:
                oid = payload.get("order_id")
                st = payload.get("status")
                if isinstance(oid, str) and isinstance(st, str):
                    statuses[oid] = st
            return statuses
