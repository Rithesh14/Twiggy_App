"""Versioned shared baskets. Serialize all actions on the basket, then lock member
profiles in UUID order. Only the owner can obtain a review or an order receipt.
"""

from datetime import timedelta
from secrets import token_urlsafe
from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Connection, Engine, func, insert, select, text, update

from ..commerce.cart import Snapshot, delivery_info, review
from ..commerce.catalogue import browse
from ..commerce.policy import inr, limits, open_at
from ..commerce.wire import Data, Denial
from ..contracts import DIETS
from .commerce import Clock, lock_kitchen, receipt, replay, require_open
from .identity import bind_actor, delivery_profile, digest, lock_memberships
from .schema import dishes, orders, profiles, quotes, restaurants, shared, users


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal[
        "create", "inspect", "join", "read", "list", "revoke", "invite", "leave", "close"
    ]
    cart_id: UUID | None = None
    restaurant_id: str | None = Field(None, pattern=r"^R[0-9]{3}$")
    limit: int | None = Field(None, strict=True, ge=1, le=21474836)
    expected_version: int | None = Field(None, strict=True, ge=0)
    invite: str | None = Field(None, pattern=r"^[A-Za-z0-9_-]{43}$", repr=False)
    consent: bool = Field(False, strict=True)
    seat: str | None = Field(None, max_length=32)

    review: str | None = Field(None, pattern=r"^[A-Za-z0-9_-]{43}$", repr=False)

    @model_validator(mode="after")
    def specific_fields(self) -> Self:
        versioned = {"cart_id", "expected_version"}
        allowed = {
            "list": set[str](),
            "read": {"cart_id", "review"},
            "inspect": {"invite"},
            "join": {"invite", "limit", "consent"},
            "create": {"restaurant_id", "limit"},
            "revoke": versioned | {"seat"},
        }.get(self.action, versioned)
        if self.model_fields_set - {"action"} - allowed:
            raise ValueError("Unexpected fields for group action")
        return self


def member(limit: int) -> Data:
    return {"seat": uuid4().hex, "limit": limit * 100, "lines": {}}


def access(db: Connection, actor: UUID, key: UUID) -> Data | None:
    bind_actor(db, actor)
    row = (
        db.execute(select(shared).where(shared.c.cart_id == key).with_for_update())
        .mappings()
        .one_or_none()
    )
    if row is None or str(actor) not in row["members"]:
        return None
    return dict(row)


def snapshot(db: Connection, actor: UUID, g: Data, clock: Clock) -> Snapshot:
    db.execute(text("select pg_advisory_xact_lock_shared(20261221,1)"))
    kitchen = g["restaurant_id"]
    lock_kitchen(db, kitchen)
    vendor = dict(
        db.execute(select(restaurants).where(restaurants.c.id == kitchen)).mappings().one()
    )
    items = {
        r["id"]: dict(r)
        for r in db.execute(select(dishes).where(dishes.c.restaurant_id == kitchen)).mappings()
    }
    people: dict[str, Data] = {}
    # Membership was resolved under the group lock. No member profile leaves this transaction.
    for uid in sorted(g["members"]):
        bind_actor(db, UUID(uid))
        p = (
            db.execute(
                select(profiles).where(profiles.c.user_id == UUID(uid)).with_for_update(read=True)
            )
            .mappings()
            .one_or_none()
        )
        if not p:
            raise Denial("PROFILE_REQUIRED")
        people[uid] = dict(p)
    bind_actor(db, actor)
    host = delivery_profile(db, people[str(g["user_id"])].copy())
    host["member_versions"] = [p["updated_at"].isoformat() for p in people.values()]
    host["diet"] = next(d for d in DIETS if any(p["diet"] == d for p in people.values()))
    host["allergens"] = sorted({a for p in people.values() for a in p["allergens"]})
    blocked = False
    amounts: dict[str, int] = {}
    for uid, m in g["members"].items():
        subtotal = 0
        for dish, n in m["lines"].items():
            if dish not in items:
                raise Denial("ITEM_UNAVAILABLE")
            amounts[dish] = amounts.get(dish, 0) + n
            subtotal += items[dish]["price_paise"] * n
        member_budget = people[uid]["budget_paise"]
        member_cap = m["limit"] if member_budget is None else min(m["limit"], member_budget)
        if subtotal > member_cap:
            blocked = True
    lines = [
        dict(dish_id=k, quantity=v, min_spice=0, max_spice=5) for k, v in sorted(amounts.items())
    ]
    cart = dict(cart_id=g["cart_id"], revision=g["revision"], **g["rules"])
    return Snapshot(
        cart,
        host,
        lines,
        items,
        {kitchen: vendor},
        minute=clock(),
        shared=True,
        contribution_blocked=blocked,
    )


def display(s: Snapshot) -> Data:
    return review(s, s.lines, limits(s.profile, s.cart, {}))


def persist(db: Connection, g: Data, s: Snapshot) -> None:
    rules = limits(s.profile, s.cart, {})
    g["revision"] += 1
    s.cart["revision"] = g["revision"]
    g["rules"] = dict(diet=rules.diet, excluded=rules.excluded, cap_paise=rules.cap_paise)
    db.execute(
        update(shared)
        .where(shared.c.cart_id == g["cart_id"])
        .values(
            **{
                k: g[k]
                for k in ("members", "revision", "rules", "expires_at", "invite_hash", "closed")
            }
        )
    )


def edit(db: Connection, actor: UUID, g: Data, q: Data, clock: Clock) -> Data:
    scoped = q | {"seat": g["members"][str(actor)]["seat"]}
    if prior := replay(db, actor, scoped):
        return prior
    if q.get("expected_version") != g["revision"]:
        raise Denial("CART_CHANGED")
    if q.get("restaurant_id", g["restaurant_id"]) != g["restaurant_id"]:
        raise Denial("CART_RESTAURANT_MISMATCH")
    if q.get("constraints") or q["operation"] == "swap":
        raise Denial("INVALID_ARGUMENTS")
    mine = g["members"][str(actor)]["lines"]
    dish = q["dish_id"]
    if q["operation"] in {"set", "remove"} and dish not in mine:
        raise Denial("NOT_FOUND")
    if q["operation"] == "remove":
        del mine[dish]
    else:
        mine[dish] = q.get("quantity", 1) + (mine.get(dish, 0) if q["operation"] == "add" else 0)
    s = snapshot(db, actor, g, clock)
    cart = display(s)
    if cart["blockers"] and q["operation"] != "remove":
        raise Denial(cart["blockers"][0])
    persist(db, g, s)
    result = receipt(db, actor, scoped, display(s))
    if q["operation"] != "remove":
        require_open(s, g["restaurant_id"], clock)
    return result


def manage(engine: Engine, actor: UUID, a: Action, clock: Clock) -> Data:
    with engine.begin() as db:
        bind_actor(db, actor)
        uid = str(actor)
        op = a.action
        if op == "list":
            rows = db.execute(
                select(shared.c.cart_id, restaurants.c.name, shared.c.user_id)
                .join(restaurants, restaurants.c.id == shared.c.restaurant_id)
                .where(~shared.c.closed)
            ).mappings()
            city = db.scalar(select(profiles.c.city).where(profiles.c.user_id == actor))
            options = db.execute(
                select(restaurants).where(restaurants.c.city == city).order_by(restaurants.c.name)
            ).mappings()
            receipts = db.scalars(
                select(orders.c.id)
                .join(shared, shared.c.order_id == orders.c.id)
                .where(shared.c.user_id == actor)
                .order_by(orders.c.placed_at.desc())
                .limit(5)
            )
            minute = clock()
            return {
                "receipts": [str(oid) for oid in receipts],
                "restaurants": [
                    {"id": r["id"], "name": r["name"]} for r in options if open_at(dict(r), minute)
                ],
                "groups": [
                    {
                        "cart_id": str(r["cart_id"]),
                        "name": r["name"],
                        "owner": r["user_id"] == actor,
                    }
                    for r in rows
                ],
            }
        if op in {"join", "create"}:
            lock_memberships(db, actor)
        code = None
        if op == "create":
            if not a.limit or not a.restaurant_id:
                raise Denial("INVALID_REQUEST")
            if not db.scalar(
                select(restaurants.c.is_open).where(restaurants.c.id == a.restaurant_id)
            ):
                raise Denial("ITEM_UNAVAILABLE")
            code = token_urlsafe(32)
            g: Data = dict(
                cart_id=uuid4(),
                user_id=actor,
                members={uid: member(a.limit)},
                restaurant_id=a.restaurant_id,
                invite_hash=digest(code),
                expires_at=db.execute(select(func.clock_timestamp())).scalar_one()
                + timedelta(minutes=15),
                revision=0,
                rules={},
                closed=False,
            )
            db.execute(insert(shared).values(**g))
        elif op in {"inspect", "join"}:
            if not a.invite:
                raise Denial("INVALID_REQUEST")
            hashed = digest(a.invite)
            db.execute(text("select set_config('twiggy.invite',:hash,true)"), {"hash": hashed})
            row = (
                db.execute(
                    select(shared)
                    .where(
                        shared.c.invite_hash == hashed,
                        ~shared.c.closed,
                        shared.c.expires_at > text("clock_timestamp()"),
                    )
                    .with_for_update()
                )
                .mappings()
                .one_or_none()
            )
            if not row:
                raise Denial("NOT_FOUND")
            g = dict(row)
            if op == "join":
                if not a.limit or not a.consent:
                    raise Denial("INVALID_REQUEST")
                if uid in g["members"]:
                    raise Denial("ALREADY_MEMBER")
                if len(g["members"]) >= 8:
                    raise Denial("GROUP_FULL")
                g["members"][uid] = member(a.limit)
        else:
            found = access(db, actor, a.cart_id) if a.cart_id else None
            if not found:
                raise Denial("NOT_FOUND")
            g = found
            if g["closed"]:
                if op == "read" and g["user_id"] == actor and g["order_id"]:
                    return {"order_id": str(g["order_id"])}
                raise Denial("NOT_FOUND")
            if op != "read" and a.expected_version != g["revision"]:
                raise Denial("CART_CHANGED")
            if op not in {"leave", "read"} and g["user_id"] != actor:
                raise Denial("NOT_FOUND")
            if op == "close":
                db.execute(
                    update(shared)
                    .where(shared.c.cart_id == g["cart_id"])
                    .values(closed=True, invite_hash=None)
                )
                return {"closed": True}
            if op in {"leave", "revoke"}:
                target = (
                    uid
                    if op == "leave"
                    else next((key for key, m in g["members"].items() if m["seat"] == a.seat), None)
                )
                if not target or target == str(g["user_id"]):
                    raise Denial("NOT_FOUND")
                del g["members"][target]
                g["invite_hash"] = None
                g["expires_at"] = db.execute(select(func.clock_timestamp())).scalar_one()
            elif op == "invite":
                code = token_urlsafe(32)
                g.update(
                    invite_hash=digest(code),
                    expires_at=db.execute(select(func.clock_timestamp())).scalar_one()
                    + timedelta(minutes=15),
                )
        s = snapshot(db, actor, g, clock)
        restaurant = s.restaurants[g["restaurant_id"]]
        if op in {"create", "join"}:
            if s.profile["city"] != restaurant["city"]:
                raise Denial("CITY_CONFLICT")
            if not open_at(restaurant, s.minute):
                raise Denial("RESTAURANT_CLOSED")
        if op == "inspect":
            rules = limits(s.profile, s.cart, {})
            already = uid in g["members"]
            return {
                "restaurant": restaurant["name"],
                "diet": rules.diet,
                "excluded": rules.excluded,
                "count": len(g["members"]),
                "already_member": already,
                "city_mismatch": s.profile["city"] != restaurant["city"],
                "is_open": open_at(restaurant, s.minute),
                **({"cart_id": str(g["cart_id"])} if already else {}),
            }
        if op == "join" and s.lines and (blockers := display(s)["blockers"]):
            raise Denial(blockers[0])
        if op == "leave":
            # The departing member cannot write a row that excludes them under RLS.
            bind_actor(db, g["user_id"])
        if op != "read":
            persist(db, g, s)
        if op == "leave":
            return {"closed": True}
        review_active = False
        if a.review:
            if g["user_id"] != actor:
                raise Denial("NOT_FOUND")
            review_active = (
                db.scalar(
                    select(quotes.c.family).where(
                        quotes.c.user_id == actor,
                        quotes.c.digest == digest(a.review),
                        quotes.c.snapshot["cart"]["cart_id"].astext == str(g["cart_id"]),
                        quotes.c.revision == g["revision"],
                        quotes.c.expires_at > func.clock_timestamp(),
                    )
                )
                is not None
            )
        mine = g["members"][uid]
        is_owner = g["user_id"] == actor
        target_uids = sorted(g["members"]) if is_owner else [uid]
        names: dict[str, str] = {}
        for mid in target_uids:
            bind_actor(db, UUID(mid))
            urow = (
                db.execute(
                    select(users.c.first_name, users.c.last_name).where(users.c.id == UUID(mid))
                )
                .mappings()
                .one_or_none()
            )
            names[mid] = (
                " ".join(part for part in (urow["first_name"], urow["last_name"]) if part)
                if urow
                else ""
            )
        bind_actor(db, actor)
        budget = db.scalar(select(profiles.c.budget_paise).where(profiles.c.user_id == actor))
        effective_limit = mine["limit"] if budget is None else min(mine["limit"], budget)
        remaining = effective_limit - sum(
            s.item(k)["price_paise"] * n for k, n in mine["lines"].items()
        )
        s.minute = clock()
        if op in {"join", "create"} and not open_at(restaurant, s.minute):
            raise Denial("RESTAURANT_CLOSED")
        cart = display(s)
        menu = []
        if s.profile["city"] == restaurant["city"]:
            menu = [
                d
                for d in browse(s, {"restaurant_id": g["restaurant_id"], "limit": 50})["dishes"]
                if s.item(d["dish_id"])["price_paise"] <= remaining
            ]
        return dict(
            **(
                {"delivery": delivery_info(s, g["restaurant_id"], cart)}
                if is_owner and s.lines
                else {}
            ),
            cart_id=str(g["cart_id"]),
            restaurant=restaurant["name"],
            owner=is_owner,
            mine=mine["lines"],
            count=len(g["members"]),
            review_active=review_active and cart["can_preview"],
            seat=mine["seat"],
            member_name=names.get(uid, ""),
            limit=mine["limit"] // 100,
            effective_limit=inr(effective_limit),
            remaining=inr(max(0, remaining)),
            profile_capped=budget is not None and budget < mine["limit"],
            seats=[m["seat"] for m in g["members"].values()] if is_owner else [],
            members=(
                [{"seat": m["seat"], "name": names.get(mid, "")} for mid, m in g["members"].items()]
                if is_owner
                else []
            ),
            cart=cart,
            menu=menu,
            city_mismatch=s.profile["city"] != restaurant["city"],
            invite=code,
            expires_at=g["expires_at"].isoformat(),
        )
