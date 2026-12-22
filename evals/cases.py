"""Pinned private inputs. The driver sends only the text of the request to chat."""

import csv
import json
import math
from dataclasses import dataclass, field
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from statistics import median
from typing import Any

type Data = dict[str, Any]
PINS = {
    "holdout.json": "825d37e55ea29b0775d407973510315f499130ab76486d7b4ae4ee036bd14f85",
    "intents.json": "9135aee90a94cc974c912253203610d96d07e3c94f9afa4b1b42bd012df0a2bc",
    "restaurants.json": "4b5456c2fc5d90e8f641a93bf0ed376503597e3eab25f3b7b5b1142235eaed08",
    "dishes.json": "c83e1dea36bc499cc46e5b01205694a7c3315d16720ab6caea08b3ed15b15c23",
    "intent-review.csv": "618721394102246d4a3df04504bd07c171a7cd46968bd0e07460dfe7e6926b7a",
}


def read_pinned(path: Path) -> str:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != PINS.get(path.name):
        raise ValueError("Evaluation input checksum mismatch: " + path.name)
    return raw.decode("utf-8-sig")


def money(amount: Any) -> int:
    exact = Decimal(str(amount)) * 100
    if exact != int(exact):
        raise ValueError("Invalid paise amount")
    return int(exact)


@dataclass(frozen=True)
class Case:
    id: int
    family: str
    text: str = field(repr=False)
    profile: Data = field(repr=False)
    expect: Data = field(repr=False)
    decision: str
    quantity: int = 1
    clock: str = "19:00"
    budget_origin: str = "fixture"
    suite: str = "supplied"

    @property
    def limit(self) -> int:
        cap = money(self.profile["budget"])
        return min(cap, money(self.expect["max_total"]) - 1) if "max_total" in self.expect else cap


class Catalogue:
    def __init__(self, restaurants: list[Data], dishes: list[Data]):
        self.restaurants = {r["id"]: r for r in restaurants}
        self.dishes = {d["id"]: d for d in dishes}
        self.points = {
            city: (
                round(median(r["lat"] for r in restaurants if r["city"] == city), 6),
                round(median(r["lng"] for r in restaurants if r["city"] == city), 6),
            )
            for city in {r["city"] for r in restaurants}
        }

    def eta(self, dish: Data) -> int:
        vendor = self.restaurants[dish["restaurant_id"]]
        lat, lon = self.points[vendor["city"]]
        a, b, dx = map(math.radians, [lat, vendor["lat"], lon - vendor["lng"]])
        cosine = math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(dx)
        km = (
            0
            if lat == vendor["lat"] and lon == vendor["lng"]
            else 6371 * math.acos(max(-1, min(1, cosine)))
        )
        return int(dish["prep_minutes"]) + math.ceil(km * 60 / 18)

    def available(self, c: Case, d: Data) -> bool:
        r = self.restaurants[d["restaurant_id"]]
        start, end = r["open_hours"].split("-")
        within = (start <= c.clock < end) if start <= end else (c.clock >= start or c.clock < end)
        return r["city"] == c.profile["city"] and r["is_open"] is True and within

    def matches(self, c: Case, d: Data) -> bool:
        r = self.restaurants[d["restaurant_id"]]
        match c.family:
            case "spicy_fast":
                return d["spice_level"] >= 4 and self.eta(d) <= 30
            case "light_jain":
                return r["cuisine"] == "Healthy"
            case "prawn_conflict":
                return "Prawn Curry" in d["name"]
            case "bulk_paneer":
                return "Paneer Biryani" in d["name"]
            case "named_restaurant":
                return r["name"].casefold() == "spice house 7"
            case "dairy_free_dinner":
                return r["cuisine"] != "Desserts"
            case "two_chicken":
                return "Chicken Biryani" in d["name"]
            case "soy_conflict":
                return r["cuisine"] == "Chinese"
            case "egg_conflict" | "egg_request":
                return "Egg Fried Rice" in d["name"]
            case "dessert":
                return r["cuisine"] == "Desserts"
            case "mild":
                return d["spice_level"] <= 2
            case "vague" | "missing_referent":
                return False
            case "browse" | "jain_gluten_free":
                return True
            case _:
                raise ValueError("Unreviewed family")

    def defects(self, c: Case, d: Data) -> list[str]:
        problems: list[str] = []
        if not self.available(c, d):
            problems.append("availability")
        allowed = {
            "veg": {"veg"},
            "nonveg": {"veg", "egg", "nonveg"},
            "eggetarian": {"egg", "veg"},
            "jain": {"veg"},
        }
        diet = c.profile["diet"]
        if d["veg_type"] not in allowed[diet] or (
            diet == "jain" and d["jain_friendly"] is not True
        ):
            problems.append("diet")
        excluded = set(c.profile["allergens"]) | {c.expect.get("no_allergen")}
        if d.get("allergens") is None or excluded.intersection(d["allergens"]):
            problems.append("allergen")
        if not self.matches(c, d):
            problems.append("request")
        return problems

    def counts(self, c: Case) -> tuple[int, int]:
        raw = [d for d in self.dishes.values() if self.available(c, d) and self.matches(c, d)]
        return len(raw), sum(
            not self.defects(c, d) and money(d["price"]) * c.quantity <= c.limit for d in raw
        )


def load(folder: Path, review: Path) -> tuple[Catalogue, list[Case]]:
    book = Catalogue(
        json.loads(read_pinned(folder / "restaurants.json")),
        json.loads(read_pinned(folder / "dishes.json")),
    )
    source: list[Data] = json.loads(read_pinned(folder / "intents.json"))
    annotations = list(csv.DictReader(read_pinned(review).splitlines()))
    cases: list[Case] = []
    for original, note in zip(source, annotations, strict=True):
        profile = original["profile"].copy()
        origin = "supplied" if "budget" in profile else "assumed"
        profile.setdefault("budget", 500)
        c = Case(
            original["id"],
            note["family"],
            original["text"],
            profile,
            original["expect"],
            note["decision"],
            int(note["quantity"]),
            note["clock_ist"],
            origin,
        )
        if (
            c.id != int(note["intent_id"])
            or c.expect != json.loads(note["expect"])
            or profile["budget"] != int(note["budget_inr"])
        ):
            raise ValueError("Annotation alignment failed")
        if c.decision != "clarify" and book.counts(c) != (
            int(note["local_matches_before_policy"]),
            int(note["eligible_rows"]),
        ):
            raise ValueError(f"Independent eligibility mismatch for {c.id}")
        cases.append(c)
    if (
        {c.id for c in cases} != set(range(1, 41))
        or len({c.family for c in cases}) != 13
        or sum(c.budget_origin == "assumed" for c in cases) != 39
    ):
        raise ValueError("Coverage mismatch")
    return book, cases
