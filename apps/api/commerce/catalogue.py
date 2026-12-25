import re
from unicodedata import normalize

from .cart import Snapshot, propose
from .policy import distance, inr, open_at, paise
from .wire import Data, Denial


def fold(s: str) -> str:
    return " ".join(normalize("NFKC", s).lower().split())


def dish_text(value: str) -> str:
    # Spoken menu labels omit parentheses. Keep every word, including size.
    return fold(value.replace("(", " ").replace(")", " "))


def browse(s: Snapshot, q: Data, replacement: tuple[str, str] | None = None) -> Data:
    if q.get("prefer_usual") and s.usual is None:
        raise Denial("FEATURE_UNAVAILABLE")
    if q.get("city", s.profile["city"]) != s.profile["city"]:
        raise Denial("CITY_CONFLICT")
    raw_query = fold(q.get("query", ""))
    query = dish_text(raw_query) or raw_query
    by_vendor: dict[str, list[Data]] = {}
    for d in s.dishes.values():
        if q.get("prefer_usual") and (not s.usual or d["id"] not in s.usual):
            continue
        by_vendor.setdefault(d["restaurant_id"], []).append(d)

    unknown_labels = False

    def eligible(r: Data) -> list[Data]:
        nonlocal unknown_labels
        if (
            not open_at(r, s.minute)
            or ("restaurant_name" in q and fold(r["name"]) != fold(q["restaurant_name"]))
            or ("cuisine" in q and fold(q["cuisine"]) != fold(r["cuisine"]))
            or r["rating"] < q.get("min_rating", 0)
        ):
            return []
        matches: list[Data] = []
        for d in by_vendor.get(r["id"], []):
            if d["rating"] < q.get("min_dish_rating", 0) or (
                "max_price" in q and d["price_paise"] > paise(q["max_price"])
            ):
                continue
            if query not in dish_text(d["name"]):
                continue
            try:
                if replacement:
                    target, mode = replacement
                    old = s.item(target)
                    constraints = dict(q)
                    if mode == "milder":
                        if d["spice_level"] >= old["spice_level"]:
                            continue
                        constraints["max_spice_level"] = old["spice_level"] - 1
                    elif d["price_paise"] >= old["price_paise"]:
                        continue
                    change = propose(
                        s,
                        {
                            "dish_id": d["id"],
                            "operation": "swap",
                            "replace_dish_id": target,
                            "constraints": constraints,
                        },
                    )
                else:
                    change = propose(
                        s, {"dish_id": d["id"], "quantity": q.get("quantity", 1), "constraints": q}
                    )
            except Denial as e:
                if e.code == "SAFETY_UNKNOWN":
                    unknown_labels = True
                if e.code == "NO_LOCATION":
                    raise
                continue
            matches.append(
                {
                    "dish_id": d["id"],
                    "price": inr(d["price_paise"]),
                    "eta_minutes": change.cart["eta_minutes"],
                    **{
                        k: d[k]
                        for k in (
                            "name",
                            "veg_type",
                            "jain_friendly",
                            "allergens",
                            "spice_level",
                            "rating",
                            "prep_minutes",
                        )
                    },
                }
            )
        return sorted(matches, key=rank)

    def rank(offer: Data) -> tuple[int, int, int, int, float, int, float, str]:
        name = fold(offer["name"])
        alias = re.sub(r"\s*\((regular|special|large|combo)\)$", "", name)
        priority = (
            2
            if query and query == dish_text(name)
            else 1
            if query and query == dish_text(alias)
            else 0
        )
        # Daypart changes ranking only after full eligibility and text matching.
        morning = ("dosa", "idli", "poha", "upma", "paratha")
        meal = ("biryani", "thali", "curry", "rice", "dal", "roti")
        snack = ("chaat", "pani puri", "samosa", "sandwich")
        hour = s.minute // 60
        preferred = morning if 5 <= hour < 11 else snack if 15 <= hour < 18 else meal
        usual = (s.usual or {}).get(offer["dish_id"], (0, 0))
        return (
            -usual[0],
            usual[1],
            -priority,
            -int(replacement is None and any(word in name for word in preferred)),
            -offer["rating"],
            offer["eta_minutes"],
            offer["price"],
            offer["dish_id"],
        )

    def page(rows: list[Data], key: str) -> Data:
        if not rows and unknown_labels:
            raise Denial("SAFETY_UNKNOWN")
        offset = int(q.get("cursor", 0))
        end = offset + q.get("limit", 10)
        return {
            "ok": True,
            key: rows[offset:end],
            "next_cursor": str(end) if end < len(rows) else None,
        }

    if "restaurant_id" in q:
        r = s.restaurants.get(q["restaurant_id"])
        if not r:
            raise Denial("NOT_FOUND")
        if r["city"] != s.profile["city"]:
            raise Denial("CITY_CONFLICT")
        return {
            **page(eligible(r), "dishes"),
            "restaurant_id": r["id"],
            "is_open": open_at(r, s.minute),
        }
    groups: list[Data] = []
    for r in s.restaurants.values():
        if r["city"] != s.profile["city"]:
            continue
        matches = eligible(r)
        if matches:
            groups.append(
                {
                    "restaurant_id": r["id"],
                    "distance_km": round(distance(s.profile, r), 3),
                    "eta_minutes": min(d["eta_minutes"] for d in matches),
                    "matches": matches,
                    **{
                        k: r[k]
                        for k in (
                            "name",
                            "city",
                            "cuisine",
                            "rating",
                            "open_hours",
                            "price_band",
                            "is_open",
                        )
                    },
                }
            )
    groups.sort(key=lambda g: rank(g["matches"][0]))
    return {**page(groups, "restaurants"), "location_source": s.profile["location_source"]}
