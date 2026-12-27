"""A locked snapshot and its writes share one actor-scoped PostgreSQL transaction."""

import json
import statistics
from collections.abc import Callable
from dataclasses import asdict
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Connection, delete, insert, select, text, update

from ..commerce.cart import Snapshot, propose
from ..commerce.policy import Restrictions, open_at
from ..commerce.wire import Data, Denial
from .identity import bind_actor, delivery_profile, digest, estimated_point
from .schema import cart_lines, cart_receipts, carts, dishes, profiles, restaurants

type Clock = Callable[[], int]


def require_open(s: Snapshot, restaurant: str, clock: Clock) -> None:
    if not open_at(s.restaurants[restaurant], clock()):
        raise Denial("RESTAURANT_CLOSED")


def lock_kitchen(db: Connection, restaurant: str) -> None:
    db.execute(text("select twiggy.lock_kitchen(:id)"), {"id": restaurant})


def load(
    db: Connection, actor: UUID, name: str, q: Data, *, turn_id: UUID | None = None
) -> Snapshot:
    bind_actor(db, actor, turn_id)
    cart = dict(
        db.execute(select(carts).where(carts.c.user_id == actor).with_for_update()).mappings().one()
    )
    if "cart_id" in q and q["cart_id"] != str(cart["cart_id"]):
        raise Denial("NOT_FOUND")
    db.execute(text("select pg_advisory_xact_lock_shared(20261221,1)"))
    profile_query = select(profiles).where(profiles.c.user_id == actor)
    checkout = name in {"preview_order", "place_order"}
    editing = name == "add_to_cart" and q["operation"] != "remove"
    if checkout or editing:
        profile_query = profile_query.with_for_update(read=True)
    profile = db.execute(profile_query).mappings().one_or_none()
    if profile is None:
        raise Denial("PROFILE_REQUIRED")
    if checkout:
        db.execute(text("select twiggy.lock_checkout_items()"))
    target = None
    if editing:
        target = db.scalar(select(dishes.c.restaurant_id).where(dishes.c.id == q["dish_id"]))
        if target is None:
            raise Denial("ITEM_UNAVAILABLE")
        lock_kitchen(db, target)
    lines = [
        dict(row)
        for row in db.execute(
            select(cart_lines).where(cart_lines.c.user_id == actor).order_by(cart_lines.c.dish_id)
        ).mappings()
    ]
    if bool(lines) != (cart["diet"] is not None) or (not lines and cart["cap_paise"] is not None):
        raise RuntimeError("Inconsistent cart limits")
    ids = [line["dish_id"] for line in lines]
    if "dish_id" in q:
        ids.append(q["dish_id"])
    relevant = dishes.c.id.in_(ids)
    if name == "search_restaurants":
        relevant = relevant | (restaurants.c.city == profile["city"])
    if name == "get_menu":
        relevant = relevant | (restaurants.c.id == q["restaurant_id"])
    stmt = select(restaurants, dishes).select_from(restaurants.outerjoin(dishes)).where(relevant)
    vendors: dict[str, Data] = {}
    items: dict[str, Data] = {}
    for row in db.execute(stmt).mappings():
        vendors[row[restaurants.c.id]] = {k.name: row[k] for k in restaurants.c}
        if row[dishes.c.id] is not None:
            items[row[dishes.c.id]] = {k.name: row[k] for k in dishes.c}
    if editing and items.get(q["dish_id"], {}).get("restaurant_id") != target:
        raise Denial("ITEM_UNAVAILABLE")
    city_rows = [r for r in vendors.values() if r["city"] == profile["city"]]
    if len(city_rows) == 20:
        center = {
            "latitude": float(
                Decimal(str(statistics.median(r["latitude"] for r in city_rows))).quantize(
                    Decimal("0.000001"), rounding=ROUND_HALF_UP
                )
            ),
            "longitude": float(
                Decimal(str(statistics.median(r["longitude"] for r in city_rows))).quantize(
                    Decimal("0.000001"), rounding=ROUND_HALF_UP
                )
            ),
        }
        resolved_profile = estimated_point(dict(profile), center)
    else:
        resolved_profile = delivery_profile(db, dict(profile))
    return Snapshot(cart, resolved_profile, lines, items, vendors)


def save(
    db: Connection, actor: UUID, s: Snapshot, lines: list[Data], rules: Restrictions | None
) -> None:
    values: Data = (
        asdict(rules)
        if rules
        else {"diet": None, "cap_paise": None, "excluded": [], "eta_limit": None}
    )
    db.execute(
        update(carts)
        .where(carts.c.user_id == actor, carts.c.revision == s.cart["revision"])
        .values(revision=s.cart["revision"] + 1, **values)
        .returning(carts.c.cart_id)
    ).one()
    db.execute(delete(cart_lines).where(cart_lines.c.user_id == actor))
    if lines:
        db.execute(insert(cart_lines), [{**line, "user_id": actor} for line in lines])


def fingerprint(data: Data) -> str:
    # Phase 4 hashes JSON.stringify bytes. Keep field order and JS spelling of
    # numbers, including coordinates where Python starts exponent notation earlier.
    def encode(v: Any) -> str:
        if isinstance(v, dict):
            return (
                "{" + ",".join(encode(k) + ":" + encode(x) for k, x in cast(Data, v).items()) + "}"
            )
        if isinstance(v, list):
            return "[" + ",".join(encode(x) for x in cast(list[Any], v)) + "]"
        if isinstance(v, float):
            if v.is_integer():
                return str(int(v))
            if 1e-6 <= abs(v) < 1e-4:
                return format(Decimal(str(v)), "f")
            if abs(v) < 1e-6:
                return str(v).replace("e-0", "e-")
        return json.dumps(v, ensure_ascii=False, allow_nan=False)

    return digest(encode(data))


def lock_request(db: Connection, actor: UUID, key: str) -> None:
    # Shared receipts reference the personal cart. Serialize this key before either
    # cart lock, so the foreign key check can't wait on another writer of this key.
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:scope, 7))"),
        {"scope": f"{actor}:{key}"},
    )


def replay(db: Connection, actor: UUID, q: Data) -> Data | None:
    if key := q.get("request_id"):
        prior = (
            db.execute(
                select(cart_receipts).where(
                    cart_receipts.c.user_id == actor, cart_receipts.c.request_id == key
                )
            )
            .mappings()
            .one_or_none()
        )
        if prior:
            if prior["fingerprint"] != fingerprint(q):
                raise Denial("REQUEST_ID_CONFLICT")
            return {"ok": True, "cart": prior["result"]}
    return None


def receipt(db: Connection, actor: UUID, q: Data, cart: Data) -> Data:
    if key := q.get("request_id"):
        db.execute(
            insert(cart_receipts).values(
                user_id=actor, request_id=key, fingerprint=fingerprint(q), result=cart
            )
        )
    return {"ok": True, "cart": cart}


def edit(db: Connection, actor: UUID, s: Snapshot, q: Data, clock: Clock) -> Data:
    if prior := replay(db, actor, q):
        return prior
    s.minute = clock()
    change = propose(s, q)
    save(db, actor, s, change.lines, change.rules)
    result = receipt(db, actor, q, change.cart)
    if q["operation"] != "remove":
        require_open(s, change.cart["restaurant_id"], clock)
    return result
