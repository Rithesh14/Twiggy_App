"""Review a cart or simulate one atomic change without mutating the loaded snapshot."""

import math
from dataclasses import dataclass

from .policy import Restrictions, distance, food_blocker, inr, limits, open_at
from .wire import Data, Denial


@dataclass
class Snapshot:
    cart: Data
    profile: Data
    lines: list[Data]
    dishes: dict[str, Data]
    restaurants: dict[str, Data]
    minute: int = 1140
    usual: dict[str, tuple[int, int]] | None = None
    shared: bool = False
    contribution_blocked: bool = False

    def item(self, key: str) -> Data:
        if key not in self.dishes:
            raise Denial("ITEM_UNAVAILABLE")
        return self.dishes[key]


def review(s: Snapshot, lines: list[Data], rules: Restrictions, *, edited: bool = False) -> Data:
    blockers: list[str] = []
    vendor = s.item(lines[0]["dish_id"])["restaurant_id"] if lines else None
    travel = prep = total = 0
    if vendor:
        r = s.restaurants[vendor]
        if r["city"] != s.profile["city"]:
            blockers.append("CITY_CONFLICT")
        if not open_at(r, s.minute):
            blockers.append("RESTAURANT_CLOSED")
        travel = math.ceil(distance(r, s.profile) * 60 / 18)
    else:
        blockers.append("EMPTY")
    items: list[Data] = []
    for line in lines:
        d = s.item(line["dish_id"])
        if d["restaurant_id"] != vendor:
            blockers.append("CART_RESTAURANT_MISMATCH")
        problem = food_blocker(d, rules)
        if problem:
            blockers.append(problem)
        if not line["min_spice"] <= d["spice_level"] <= line["max_spice"]:
            blockers.append("SPICE_MISMATCH")
        n = line["quantity"]
        if type(n) is not int or not 1 <= n <= 99:
            raise Denial("QUANTITY_INVALID")
        cost = d["price_paise"] * n
        total += cost
        prep = max(prep, d["prep_minutes"])
        items.append(
            {
                "dish_id": d["id"],
                "name": d["name"],
                "quantity": n,
                "unit_price": inr(d["price_paise"]),
                "line_total": inr(cost),
            }
        )
    eta = prep + travel if lines else None
    if (rules.cap_paise is not None and total > rules.cap_paise) or s.contribution_blocked:
        blockers.append("BUDGET_EXCEEDED")
    if eta is not None and rules.eta_limit is not None and eta > rules.eta_limit:
        blockers.append("ETA_EXCEEDED")
    return {
        "cart_id": str(s.cart["cart_id"]),
        "version": s.cart["revision"] + int(edited),
        "restaurant_id": vendor,
        "items": items,
        "subtotal": inr(total),
        "fees": 0,
        "total": inr(total),
        "currency": "INR",
        "eta_minutes": eta,
        "effective_constraints": rules.public(),
        "can_preview": not blockers,
        "blockers": list(dict.fromkeys(blockers)),
    }


@dataclass
class Change:
    lines: list[Data]
    rules: Restrictions | None
    cart: Data


def propose(s: Snapshot, q: Data) -> Change:
    if q.get("expected_version", s.cart["revision"]) != s.cart["revision"]:
        raise Denial("CART_CHANGED")
    d = s.item(q["dish_id"])
    op = q.get("operation", "add")
    c = q.get("constraints", {})
    old = next(
        (line for line in s.lines if line["dish_id"] == q.get("replace_dish_id", d["id"])), None
    )
    if op != "add" and old is None:
        raise Denial("NOT_FOUND")
    if q.get("restaurant_id", d["restaurant_id"]) != d["restaurant_id"]:
        raise Denial("CART_RESTAURANT_MISMATCH")
    if op == "swap":
        if s.item(q["replace_dish_id"])["restaurant_id"] != d["restaurant_id"]:
            raise Denial("CART_RESTAURANT_MISMATCH")
        if any(line["dish_id"] == d["id"] for line in s.lines):
            raise Denial("DUPLICATE_LINE")
    lines = [
        {**line, "unit_paise": s.item(line["dish_id"])["price_paise"]}
        for line in s.lines
        if line is not old
    ]
    if op != "remove":
        base = old or {}
        n = (
            base.get("quantity", 0) + q.get("quantity", 1)
            if op == "add"
            else q.get("quantity", base.get("quantity", 1))
        )
        if n > 99:
            raise Denial("QUANTITY_INVALID")
        if op == "swap" and ("min_spice_level" in c or "max_spice_level" in c):
            base = {}
        lines.append(
            {
                "dish_id": d["id"],
                "quantity": n,
                "unit_paise": d["price_paise"],
                "min_spice": max(base.get("min_spice", 0), c.get("min_spice_level", 0)),
                "max_spice": min(base.get("max_spice", 5), c.get("max_spice_level", 5)),
            }
        )
    lines.sort(key=lambda line: line["dish_id"])
    rules = limits(s.profile, s.cart, c) if lines else None
    cart = review(s, lines, rules or limits(s.profile, {}, {}), edited=True)
    if op != "remove" and cart["blockers"]:
        raise Denial(cart["blockers"][0])
    return Change(lines, rules, cart)
