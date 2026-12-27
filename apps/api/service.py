"""Own a single transaction per operation regardless of transport."""

from uuid import UUID

from sqlalchemy import Engine, select, text

from .availability import minute_ist
from .commerce.cart import delivery_info, review
from .commerce.catalogue import browse
from .commerce.policy import limits, next_opening, open_at
from .commerce.wire import CityClosed, Data, Denial, checked, validate
from .db import groups
from .db.commerce import edit, load, lock_request
from .db.identity import bind_actor
from .db.memory import favourites
from .db.orders import lookup, place, preview
from .db.schema import quotes
from .delegation import Grant


class Commerce:
    def __init__(self, engine: Engine, clock: str | None = None):
        self.engine = engine
        self.clock = clock

    def minute(self) -> int:
        return minute_ist(self.clock)

    def run(
        self,
        actor: UUID,
        name: str,
        raw: object,
        *,
        mcp: bool = False,
        grant: Grant | None = None,
        metadata: Data | None = None,
    ) -> Data:
        q = validate(name, raw, mcp=mcp)
        with self.engine.begin() as db:
            turn_id = grant.turn if grant else None
            result: Data | Denial
            if name in {"track_order", "cancel_order"}:
                if turn_id:
                    db.execute(
                        text("select set_config('twiggy.turn_id',:id,true)"), {"id": str(turn_id)}
                    )
                result = lookup(db, actor, q["order_id"], name == "cancel_order")
            else:
                if name == "add_to_cart" and q.get("request_id"):
                    if turn_id:
                        bind_actor(db, actor, turn_id)
                        turn_id = None
                    lock_request(db, actor, q["request_id"])
                key = q.get("cart_id")
                if name == "place_order":
                    bind_actor(db, actor, turn_id)
                    turn_id = None
                    key = db.scalar(
                        select(quotes.c.snapshot["cart"]["cart_id"].astext).where(
                            quotes.c.user_id == actor
                        )
                    )
                group = groups.access(db, actor, UUID(key)) if key else None
                if group:
                    if turn_id:
                        db.execute(
                            text("select set_config('twiggy.turn_id',:id,true)"),
                            {"id": str(turn_id)},
                        )
                    if group["closed"] or (
                        name in {"preview_order", "place_order"} and group["user_id"] != actor
                    ):
                        raise Denial("NOT_FOUND")
                    if name == "add_to_cart":
                        return checked(name, groups.edit(db, actor, group, q, self.minute))
                    if name == "preview_order" and "expected_version" not in q:
                        raise Denial("CART_CHANGED")
                    s = groups.snapshot(db, actor, group, self.minute)
                else:
                    s = load(db, actor, name, q, turn_id=turn_id)
                s.minute = self.minute()
                if name in {"search_restaurants", "get_menu"}:
                    if q.get("prefer_usual"):
                        s.usual = favourites(db, actor)
                    result = browse(s, q, grant.replacement if grant else None)
                    if (
                        grant
                        and name == "search_restaurants"
                        and not result["restaurants"]
                        and not any(
                            r["city"] == s.profile["city"] and open_at(r, s.minute)
                            for r in s.restaurants.values()
                        )
                    ):
                        raise CityClosed(
                            next_opening(s.restaurants.values(), s.profile["city"], s.minute)
                        )
                elif name == "view_cart":
                    result = {"ok": True, "cart": review(s, s.lines, limits(s.profile, s.cart, {}))}
                elif name == "add_to_cart":
                    if grant and grant.replacement:
                        old, mode = grant.replacement
                        if q.get("replace_dish_id") != old or q["operation"] != "swap":
                            raise Denial("INVALID_ARGUMENTS")
                        field = "spice_level" if mode == "milder" else "price_paise"
                        if s.item(q["dish_id"])[field] >= s.item(old)[field]:
                            raise Denial("ITEM_UNAVAILABLE")
                    result = edit(db, actor, s, q, self.minute)
                elif name == "preview_order":
                    result = preview(
                        db, actor, s, q, self.minute, grant.challenge if grant else None
                    )
                elif name == "place_order":
                    result = place(db, actor, s, q, self.minute, grant.challenge if grant else None)
                else:
                    raise Denial("FEATURE_UNAVAILABLE")
                if grant and metadata is not None and isinstance(result, dict):
                    if name == "get_menu":
                        metadata["twiggy/delivery"] = delivery_info(s, q["restaurant_id"])
                    elif (cart := result.get("cart")) and cart.get("restaurant_id"):
                        metadata["twiggy/delivery"] = delivery_info(s, cart["restaurant_id"], cart)
            if not isinstance(result, Denial):
                return checked(name, result)
        # Only invalidated previews and due transitions must persist on denial.
        raise result
