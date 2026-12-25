"""Compute the exact reviewed facts from the current locked catalogue and profile."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from .cart import Snapshot, review
from .policy import limits
from .wire import Data, Denial


def instant(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def reference_row(row: Data) -> Data:
    # Drizzle's selected column order and JS field names are part of the Phase 4 digest.
    result: Data = {}
    for key, value in row.items():
        head, *tail = key.split("_")
        name = head + "".join(part.capitalize() for part in tail)
        result[name] = (
            instant(value)
            if isinstance(value, datetime)
            else str(value)
            if isinstance(value, UUID)
            else value
        )
    return result


@dataclass
class Review:
    cart: Data
    label: str
    facts: Data
    constraints: Data
    total: int

    def display(self, token: str, expiry: datetime, second: bool) -> Data:
        return {
            "confirmation_id": token,
            "expires_at": instant(expiry),
            "cart": self.cart,
            "delivery_label": self.label,
            "requires_second_confirmation": second,
        }


def evaluate(s: Snapshot, c: Data) -> Review:
    lines = [
        {
            **line,
            "min_spice": max(line["min_spice"], c.get("min_spice_level", 0)),
            "max_spice": min(line["max_spice"], c.get("max_spice_level", 5)),
        }
        for line in s.lines
    ]
    cart = review(s, lines, limits(s.profile, s.cart, c))
    if cart["blockers"]:
        raise Denial(cart["blockers"][0])
    p = s.profile
    address = p.get("address") or (
        "Simulated location" if p["location_source"] == "city_median" else None
    )
    if not address:
        raise Denial("NO_LOCATION")
    facts = {
        "cart": cart,
        "profile": reference_row(p),
        "lines": [reference_row(line) for line in lines],
        "restaurant": reference_row(s.restaurants[cart["restaurant_id"]]),
        "dishes": [reference_row(s.item(line["dish_id"])) for line in lines],
    }
    total = sum(s.item(line["dish_id"])["price_paise"] * line["quantity"] for line in lines)
    return Review(cart, f"{address} • {p['city']}", facts, c, total)
