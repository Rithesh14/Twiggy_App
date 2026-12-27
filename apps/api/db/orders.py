"""PostgreSQL quote, placement and lifecycle operations within the caller's transaction."""

import re
from dataclasses import asdict
from secrets import token_urlsafe
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert

from ..commerce.cart import Snapshot
from ..commerce.checkout import Review, evaluate, instant
from ..commerce.policy import estimate_delivery, inr, open_at
from ..commerce.wire import Data, Denial, validate
from .commerce import Clock, fingerprint, require_open, save
from .identity import bind_actor, digest
from .schema import order_events, order_items, orders, placement_attempts, quotes, shared


def preview(
    db: Connection, actor: UUID, s: Snapshot, q: Data, clock: Clock, delegated: str | None = None
) -> Data:
    if q.get("expected_version", s.cart["revision"]) != s.cart["revision"]:
        raise Denial("CART_CHANGED")
    review = evaluate(s, q.get("constraints", {}))
    token = delegated or token_urlsafe(32)
    fields = {
        "family": uuid4(),
        "digest": digest("genie:" + token if delegated else token),
        "revision": s.cart["revision"],
        "stage": 1,
        "expires_at": text("clock_timestamp()+interval '5 minutes'"),
        "constraints": review.constraints,
        "snapshot": {"cart": review.cart, "delivery_label": review.label},
        "fingerprint": fingerprint(review.facts),
    }
    expiry = db.execute(
        insert(quotes)
        .values(user_id=actor, **fields)
        .on_conflict_do_update(index_elements=[quotes.c.user_id], set_=fields)
        .returning(quotes.c.expires_at)
    ).scalar_one()
    if db.scalar(select(func.clock_timestamp() >= expiry)):
        raise Denial("CONFIRMATION_EXPIRED")
    require_open(s, review.cart["restaurant_id"], clock)
    return {"ok": True, **review.display(token, expiry, review.total > 200000)}


def receipt_estimate(engine: Engine, actor: UUID, order_id: UUID) -> dict[str, int]:
    """Only expose the original timing, including on terminal orders."""
    with engine.begin() as db:
        bind_actor(db, actor)
        row = db.execute(
            select(orders.c.eta_minutes, orders.c.constraints["delivery"]).where(
                orders.c.user_id == actor, orders.c.id == order_id
            )
        ).one_or_none()
    if row is None:
        raise Denial("NOT_FOUND")
    eta, detail = row
    result = {"eta_minutes": int(eta)}
    # Legacy receipts have no component snapshot. Never reconstruct one from today's menu.
    if isinstance(detail, dict):
        detail = cast(Data, detail)
        prep, travel = detail.get("prep_minutes"), detail.get("travel_minutes")
        if (
            type(prep) is int
            and type(travel) is int
            and min(prep, travel) >= 0
            and prep + travel == eta
        ):
            result.update(prep_minutes=prep, travel_minutes=travel)
    return result


def recent_orders(engine: Engine, actor: UUID, limit: int = 5) -> list[Data]:
    """Return the owner's latest personal and group orders, advancing due statuses."""
    with engine.begin() as db:
        bind_actor(db, actor)
        ids = list(
            db.scalars(
                select(orders.c.id)
                .where(orders.c.user_id == actor)
                .order_by(orders.c.placed_at.desc(), orders.c.id.desc())
                .limit(limit)
            ).all()
        )
        if not ids:
            return []
        rows = (
            db.execute(
                select(orders)
                .where(orders.c.user_id == actor, orders.c.id.in_(ids))
                .order_by(orders.c.placed_at.desc(), orders.c.id.desc())
            )
            .mappings()
            .all()
        )
        touched = False
        for row in rows:
            if row["status"] not in {"DELIVERED", "CANCELLED"}:
                db.execute(text("select twiggy.touch_order(:id,false)"), {"id": row["id"]})
                touched = True
        if touched:
            rows = (
                db.execute(
                    select(orders)
                    .where(orders.c.user_id == actor, orders.c.id.in_(ids))
                    .order_by(orders.c.placed_at.desc(), orders.c.id.desc())
                )
                .mappings()
                .all()
            )
        return [summary(dict(row)) for row in rows]


def summary(row: Data) -> Data:
    status = row["status"]
    return {
        "order_id": str(row["id"]),
        "restaurant_id": row["restaurant_id"],
        "status": status,
        "total": inr(row["total_paise"]),
        "currency": "INR",
        "eta_minutes": None
        if status == "CANCELLED"
        else 0
        if status == "DELIVERED"
        else row["eta_minutes"],
        "updated_at": instant(row["updated_at"]),
    }


def commit_order(db: Connection, actor: UUID, family: UUID, s: Snapshot, review: Review) -> Data:
    c = review.cart
    p = s.profile
    estimate = estimate_delivery(
        s.restaurants[c["restaurant_id"]],
        p,
        (s.item(line["dish_id"])["prep_minutes"] for line in s.lines),
    )
    now = func.statement_timestamp()
    row = (
        db.execute(
            insert(orders)
            .values(
                user_id=actor,
                family=family,
                cart_id=s.cart["cart_id"],
                revision=c["version"],
                restaurant_id=c["restaurant_id"],
                total_paise=review.total,
                fees_paise=0,
                eta_minutes=c["eta_minutes"],
                destination={
                    "address": p["address"],
                    "city": p["city"],
                    "latitude": p["latitude"],
                    "longitude": p["longitude"],
                    "source": p["location_source"],
                },
                constraints={
                    "effective": c["effective_constraints"],
                    "preview": review.constraints,
                    "delivery": {**asdict(estimate), "eta_minutes": estimate.eta_minutes},
                },
                status="PLACED",
                placed_at=now,
                updated_at=now,
                next_due_at=text("statement_timestamp()+interval '15 seconds'"),
            )
            .returning(orders)
        )
        .mappings()
        .one()
    )
    db.execute(
        insert(order_items),
        [
            {
                "user_id": actor,
                "order_id": row["id"],
                "dish_id": i["dish_id"],
                "name": i["name"],
                "quantity": i["quantity"],
                "unit_paise": s.item(i["dish_id"])["price_paise"],
            }
            for i in c["items"]
        ],
    )
    db.execute(
        insert(order_events).values(
            user_id=actor, order_id=row["id"], seq=1, status="PLACED", at=row["placed_at"]
        )
    )
    return summary(dict(row))


def place(
    db: Connection, actor: UUID, s: Snapshot, q: Data, clock: Clock, delegated: str | None = None
) -> Data | Denial:
    owned = quotes.c.user_id == actor
    spent = digest(("genie:" if delegated else "") + q["confirmation_id"])
    active = (
        db.execute(select(quotes).where(owned, quotes.c.digest == spent).with_for_update())
        .mappings()
        .one_or_none()
    )
    if active is None:
        raise Denial("CONFIRMATION_INVALID")

    # Return stale denials to the transaction owner so discarding the quote commits.
    def invalidate(code: str) -> Denial:
        db.execute(delete(quotes).where(owned))
        return Denial(code)

    if db.scalar(select(func.clock_timestamp() >= quotes.c.expires_at).where(owned)):
        return invalidate("CONFIRMATION_EXPIRED")
    s.minute = clock()
    if active["revision"] != s.cart["revision"]:
        return invalidate("QUOTE_STALE")
    try:
        safe = validate("preview_order", {"constraints": active["constraints"]})
        reviewed = evaluate(s, safe["constraints"])
    except Denial:
        return invalidate("QUOTE_STALE")
    if fingerprint(reviewed.facts) != active["fingerprint"]:
        return invalidate("QUOTE_STALE")
    key = digest(q["request_id"]) if "request_id" in q else None
    if key and db.scalar(
        select(placement_attempts.c.digest).where(
            placement_attempts.c.user_id == actor, placement_attempts.c.request_key == key
        )
    ):
        raise Denial("REQUEST_ID_CONFLICT")
    expiry = active["expires_at"]
    restaurant = s.restaurants[reviewed.cart["restaurant_id"]]

    def timing_error() -> str | None:
        if db.scalar(select(func.clock_timestamp() >= expiry)):
            return "CONFIRMATION_EXPIRED"
        if not open_at(restaurant, clock()):
            return "QUOTE_STALE"
        return None

    rotate = active["stage"] == 1 and reviewed.total > 200000
    if not rotate:
        # Take publish_change's per-owner lock before starting the simulator clock.
        db.execute(
            text("select pg_advisory_xact_lock(hashtextextended(:uid,5))"), {"uid": str(actor)}
        )
        if reason := timing_error():
            return invalidate(reason)

    # Either approval can wait again, e.g. while writing the placement receipt.
    # Roll back all provisional writes but commit disposal of an invalid quote.
    pending = db.begin_nested()
    oid = None
    if rotate:
        fresh = delegated or token_urlsafe(32)
        if fresh == q["confirmation_id"]:
            pending.rollback()
            return invalidate("CONFIRMATION_INVALID")
        db.execute(
            update(quotes)
            .where(owned, quotes.c.stage == 1)
            .values(digest=digest("genie:" + fresh if delegated else fresh), stage=2)
            .returning(quotes.c.family)
        ).one()
        result: Data = {
            "ok": False,
            "code": "RECONFIRM_REQUIRED",
            "retryable": False,
            "message": "No order placed. Show the renewed preview and ask for a second approval.",
            **reviewed.display(fresh, active["expires_at"], False),
        }
    else:
        order = commit_order(db, actor, active["family"], s, reviewed)
        db.execute(delete(quotes).where(owned))
        oid = UUID(order["order_id"])
        if s.shared:
            db.execute(
                update(shared)
                .where(
                    shared.c.cart_id == s.cart["cart_id"],
                    shared.c.user_id == actor,
                    shared.c.revision == s.cart["revision"],
                    ~shared.c.closed,
                )
                .values(closed=True, invite_hash=None, order_id=oid)
                .returning(shared.c.cart_id)
            ).one()
        else:
            save(db, actor, s, [], None)
        result = {"ok": True, "order": order}
    db.execute(
        insert(placement_attempts).values(
            user_id=actor, digest=spent, request_key=key, order_id=oid
        )
    )
    if reason := timing_error():
        pending.rollback()
        return invalidate(reason)
    pending.commit()
    return result


def lookup(db: Connection, actor: UUID, ref: str, cancel: bool) -> Data | Denial:
    bind_actor(db, actor)
    if not cancel and ref.startswith("request:"):
        oid = db.scalar(
            select(placement_attempts.c.order_id).where(
                placement_attempts.c.user_id == actor,
                placement_attempts.c.request_key == digest(ref[8:]),
            )
        )
        if oid is None:
            raise Denial("NOT_FOUND")
    elif re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", ref):
        oid = UUID(ref)
    else:
        raise Denial("NOT_FOUND")
    db.execute(text("select twiggy.touch_order(:id,:cancel)"), {"id": oid, "cancel": cancel})
    row = (
        db.execute(select(orders).where(orders.c.user_id == actor, orders.c.id == oid))
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise Denial("NOT_FOUND")
    result: Data = {"ok": True, "order": summary(dict(row))}
    if cancel:
        if row["status"] != "CANCELLED":
            return Denial("TOO_LATE_TO_CANCEL")
    else:
        events = db.execute(
            select(order_events)
            .where(order_events.c.user_id == actor, order_events.c.order_id == oid)
            .order_by(order_events.c.seq)
        ).mappings()
        result["events"] = [{"status": e["status"], "at": instant(e["at"])} for e in events]
    return result
