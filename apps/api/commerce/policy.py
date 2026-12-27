"""Pure pricing, food safety and availability rules. Monetary arithmetic uses paise."""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, cast

from ..availability import Hours, label, schedule
from ..contracts import DIETS, TAGS, TRAVEL_KMH
from .wire import Data, Denial


def paise(amount: Any) -> int:
    return int(Decimal(str(amount)) * 100)


def inr(n: int) -> int | float:
    return n // 100 if n % 100 == 0 else n / 100


def _hours(restaurant: Data) -> Hours | None:
    raw = restaurant.get("open_hours")
    if restaurant.get("is_open") is not True or not isinstance(raw, str):
        return None
    return schedule(raw)


def open_at(restaurant: Data, minute: int = 19 * 60) -> bool:
    if type(minute) is not int or not 0 <= minute < 1440:
        raise Denial("BAD_CLOCK")

    window = _hours(restaurant)
    return window is not None and window.contains(minute)


def next_opening(restaurants: Iterable[Data], city: str, minute: int) -> str | None:
    starts = (window.start for r in restaurants if r["city"] == city and (window := _hours(r)))
    start = min(starts, key=lambda t: (t - minute) % 1440, default=None)
    return label(start, tomorrow=start < minute) if start is not None else None


def distance(a: Data, b: Data) -> float:
    for p in (a, b):
        if any(
            type(p.get(k)) not in (int, float) or not abs(p[k]) <= bound
            for k, bound in (("latitude", 90), ("longitude", 180))
        ):
            raise Denial("NO_LOCATION")
    dy = math.radians(a["latitude"] - b["latitude"])
    dx = math.radians(a["longitude"] - b["longitude"])
    h = (
        math.sin(dy / 2) ** 2
        + math.cos(math.radians(a["latitude"]))
        * math.cos(math.radians(b["latitude"]))
        * math.sin(dx / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(min(1, h)))


@dataclass(frozen=True)
class DeliveryEstimate:
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    location_source: str

    @property
    def eta_minutes(self) -> int:
        return self.prep_minutes + self.travel_minutes


def estimate_delivery(
    restaurant: Data, profile: Data, preparation: Iterable[int]
) -> DeliveryEstimate:
    """One kitchen prepares in parallel. Round travel once, before adding prep."""
    km = distance(restaurant, profile)
    return DeliveryEstimate(
        distance_km=km,
        prep_minutes=max(preparation),
        travel_minutes=math.ceil(km * 60 / TRAVEL_KMH),
        location_source=profile.get("location_source", "unknown"),
    )


def valid_tags(tags: Any) -> bool:
    return isinstance(tags, list) and all(
        isinstance(t, str) and t in TAGS for t in cast(list[object], tags)
    )


@dataclass(frozen=True)
class Restrictions:
    diet: str
    excluded: list[str]
    cap_paise: int | None
    eta_limit: int | None

    def public(self) -> Data:
        result: Data = {
            "diet": self.diet,
            "exclude_allergens": self.excluded,
        }
        if self.cap_paise is not None:
            result["max_total"] = inr(max(0, self.cap_paise))
        if self.eta_limit is not None:
            result["max_eta_minutes"] = self.eta_limit
        return result


def limits(profile: Data, cart: Data, c: Data) -> Restrictions:
    tags: list[Any] = [
        profile.get("allergens"),
        cart.get("excluded", []),
        c.get("exclude_allergens", []),
    ]
    diets = [
        profile.get("diet"),
        cart.get("diet") or "nonveg",
        c.get("diet", "nonveg"),
        "veg" if c.get("veg_only") else "nonveg",
    ]
    if not all(valid_tags(t) for t in tags) or any(d not in DIETS for d in diets):
        raise Denial("SAFETY_UNKNOWN")
    caps = [
        v
        for v in (
            profile.get("budget_paise"),
            cart.get("cap_paise"),
            paise(c["max_total"]) - int(c.get("strict_under", False)) if "max_total" in c else None,
        )
        if v is not None
    ]
    cap = min(caps, default=None)
    eta = [v for v in [cart.get("eta_limit"), c.get("max_eta_minutes")] if v is not None]
    return Restrictions(
        next(d for d in DIETS if d in diets),
        sorted({t for group in tags for t in group}),
        cap,
        min(eta, default=None),
    )


def food_blocker(d: Data, r: Restrictions) -> str | None:
    tags = d.get("allergens")
    kind = d.get("veg_type")
    jain = d.get("jain_friendly")
    if (
        not valid_tags(tags)
        or kind not in ("veg", "egg", "nonveg")
        or type(jain) is not bool
        or (jain and kind != "veg")
        or (kind == "egg" and "egg" not in d["allergens"])
        or (kind == "veg" and "egg" in d["allergens"])
    ):
        return "SAFETY_UNKNOWN"
    if (
        (r.diet == "jain" and not jain)
        or (r.diet == "veg" and kind != "veg")
        or (r.diet == "eggetarian" and kind == "nonveg")
    ):
        return "DIET_CONFLICT"
    return "ALLERGEN_CONFLICT" if set(r.excluded).intersection(d["allergens"]) else None
