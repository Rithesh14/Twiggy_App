"""Private-source parity checks. No external service, persistent report or copied fixtures."""

import math
import os
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from statistics import median

import httpx
import pytest
from conftest import PROFILE
from test_commerce import client_for_catalogue as client_for_catalogue

from apps.api.commerce.policy import open_at
from apps.api.commerce.wire import Data
from apps.api.seed import load

pytestmark = pytest.mark.skipif(not os.getenv("CATALOGUE_DIR"), reason="needs private catalogue")


def _minute(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return 60 * int(hours) + int(minutes)


def _serves(vendor: Data, minute: int) -> bool:
    start, end = map(_minute, vendor["open_hours"].split("-"))
    return vendor["is_open"] is True and (minute - start) % 1440 < (end - start) % 1440


def test_every_source_schedule_for_a_full_day():
    vendors = load(Path(os.environ["CATALOGUE_DIR"]), "restaurants", "R", 120, 3)
    for r in vendors:
        for minute in range(1440):
            if open_at(r, minute) != _serves(r, minute):
                pytest.fail(f"Opening mismatch for {r['id']} at minute {minute}")


def _median(city: list[Data], key: str) -> float:
    value = median(Decimal(str(r[key])) for r in city)
    return float(value.quantize(Decimal(".000001"), rounding=ROUND_HALF_UP))


def _km(center: tuple[float, float], vendor: Data) -> float:
    # Independent spherical law of cosines, separate from the Haversine implementation.
    a, b = map(math.radians, (center[0], vendor["lat"]))
    delta = math.radians(center[1] - vendor["lng"])
    cosine = math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(delta)
    return 6371 * math.acos(max(-1, min(1, cosine)))


@pytest.mark.integration
def test_six_city_search_matches_independent_eta_and_caps(client_for_catalogue: httpx.Client):
    folder = Path(os.environ["CATALOGUE_DIR"])
    vendors = load(folder, "restaurants", "R", 120, 3)
    dishes = load(folder, "dishes", "D", 3000, 4)
    profile = {k: v for k, v in PROFILE.items() if k not in {"latitude", "longitude"}}
    counts = {0: 0, 25: 0, 30: 0}
    for city in sorted({r["city"] for r in vendors}):
        rows = [r for r in vendors if r["city"] == city]
        center = (_median(rows, "lat"), _median(rows, "lng"))
        settings = dict(profile, city=city, diet="nonveg", allergens=[], use_city_estimate=True)
        client_for_catalogue.put("/api/profile", json=settings).raise_for_status()
        distances = {r["id"]: _km(center, r) for r in rows if _serves(r, 19 * 60)}
        expected = {
            d["id"]: (
                d["restaurant_id"],
                d["prep_minutes"],
                d["prep_minutes"] + math.ceil(distances[d["restaurant_id"]] / 0.3),
            )
            for d in dishes
            if d["restaurant_id"] in distances
        }
        for limit in counts:
            params = {"limit": 50}
            if limit:
                params["max_eta_minutes"] = limit
            response = client_for_catalogue.get("/api/restaurants", params=params)
            data = response.raise_for_status().json()
            assert data["location_source"] == "city_median" and not data["next_cursor"]
            actual: dict[str, tuple[str, int, int]] = {}
            for group in data["restaurants"]:
                kitchen = group["restaurant_id"]
                assert group["distance_km"] == pytest.approx(distances[kitchen], abs=0.000501)
                assert group["eta_minutes"] == min(d["eta_minutes"] for d in group["matches"])
                for dish in group["matches"]:
                    assert dish["dish_id"] not in actual
                    actual[dish["dish_id"]] = (kitchen, dish["prep_minutes"], dish["eta_minutes"])
            wanted = {
                key: values for key, values in expected.items() if not limit or values[2] <= limit
            }
            if actual != wanted:
                pytest.fail(
                    f"Search mismatch for {city}, limit {limit}, expected {len(wanted)}, got {len(actual)}"
                )
            counts[limit] += len(actual)
    assert counts[0] + 25 * sum(not _serves(r, 19 * 60) for r in vendors) == len(dishes)
    print("Verified dish counts by minute cap (0 means uncapped)", counts)
