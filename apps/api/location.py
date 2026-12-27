"""Reverse geocoding through OpenStreetMap Nominatim with caching, throttling and privacy bounds."""

from collections import OrderedDict
from decimal import Decimal
from threading import Lock
from time import monotonic, sleep
from typing import Any, cast

import httpx
from pydantic import field_validator

from .commerce.policy import distance
from .contracts import City, Input

_CITY_CENTERS: dict[City, tuple[float, float]] = {
    "Bengaluru": (12.96194, 77.595915),
    "Chennai": (13.063035, 80.266845),
    "Delhi": (28.62273, 77.215905),
    "Hyderabad": (17.381755, 78.45808),
    "Mumbai": (19.0527, 72.871245),
    "Pune": (18.51207, 73.86963),
}

_ALIASES: dict[str, City] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "bengaluru urban": "Bengaluru",
    "bangalore urban": "Bengaluru",
    "chennai": "Chennai",
    "madras": "Chennai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "central delhi": "Delhi",
    "east delhi": "Delhi",
    "new delhi district": "Delhi",
    "north delhi": "Delhi",
    "north east delhi": "Delhi",
    "north west delhi": "Delhi",
    "shahdara": "Delhi",
    "south delhi": "Delhi",
    "south east delhi": "Delhi",
    "south west delhi": "Delhi",
    "west delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "secunderabad": "Hyderabad",
    "greater hyderabad": "Hyderabad",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "greater mumbai": "Mumbai",
    "mumbai suburban": "Mumbai",
    "mumbai city": "Mumbai",
    "pune": "Pune",
    "poona": "Pune",
}
_USER_AGENT = "TwiggyGenie/1.0 (https://github.com/Rithesh14/Twiggy_App)"
_URL = "https://nominatim.openstreetmap.org/reverse"
_CACHE_MAX = 256
_CACHE_TTL_S = 3600.0
_MIN_INTERVAL_S = 1.0

_lock = Lock()
_cache: OrderedDict[tuple[float, float], tuple[float, dict[str, Any]]] = OrderedDict()
_last_call = 0.0


class Coordinates(Input):
    latitude: float
    longitude: float

    @field_validator("latitude", "longitude", mode="before")
    @classmethod
    def coerce_number(cls, value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise ValueError("Invalid coordinate")
        number = float(value)
        if not (number == number and abs(number) != float("inf")):
            raise ValueError("Invalid coordinate")
        return number

    @field_validator("latitude")
    @classmethod
    def check_lat(cls, value: float) -> float:
        if not -90.0 <= value <= 90.0:
            raise ValueError("Latitude out of range")
        return value

    @field_validator("longitude")
    @classmethod
    def check_lon(cls, value: float) -> float:
        if not -180.0 <= value <= 180.0:
            raise ValueError("Longitude out of range")
        return value


def _clean_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.replace("\0", "").split())
    return cleaned or None


def _match_city(address: dict[str, Any]) -> tuple[City | None, str | None]:
    raw_city: str | None = None
    for key in ("city", "town", "village", "municipality", "state_district"):
        value = _clean_text(address.get(key))
        if value:
            raw_city = value
            break
    for key in (
        "city",
        "town",
        "village",
        "municipality",
        "city_district",
        "county",
        "state_district",
        "state",
    ):
        value = _clean_text(address.get(key))
        if not value:
            continue
        matched = _ALIASES.get(value.lower())
        if matched is not None:
            return matched, raw_city or matched
    return None, raw_city


def nearest_city(latitude: float, longitude: float) -> tuple[City, float]:
    origin: dict[str, Any] = {"latitude": latitude, "longitude": longitude}
    best_city: City = "Bengaluru"
    best_km = float("inf")
    for city, (lat, lng) in _CITY_CENTERS.items():
        km = distance(origin, {"latitude": lat, "longitude": lng})
        if km < best_km:
            best_city = city
            best_km = km
    return best_city, round(best_km, 1)


def _city_distance(city: City, latitude: float, longitude: float) -> float:
    lat, lng = _CITY_CENTERS[city]
    return round(
        distance(
            {"latitude": latitude, "longitude": longitude}, {"latitude": lat, "longitude": lng}
        ),
        1,
    )


def _format_address(
    payload: dict[str, Any], address: dict[str, Any], city: City | None, raw_city: str | None
) -> str | None:
    parts: list[str] = []
    seen: set[str] = set()

    def add(item: str | None) -> None:
        if not item:
            return
        norm = item.lower()
        if norm in seen:
            return
        seen.add(norm)
        parts.append(item)

    house = _clean_text(address.get("house_number"))
    road = _clean_text(address.get("road"))
    if house and road:
        add(f"{house} {road}")
    else:
        add(road)
    for key in ("neighbourhood", "residential", "quarter", "suburb"):
        add(_clean_text(address.get(key)))
    locality = city or raw_city
    if not parts:
        for key in ("village", "town", "city_district", "amenity"):
            candidate = _clean_text(address.get(key))
            if candidate and (not locality or candidate.lower() != locality.lower()):
                add(candidate)
    postcode = _clean_text(address.get("postcode"))
    if locality and postcode:
        add(f"{locality} {postcode}")
    else:
        add(locality)
        add(postcode)
    if not parts:
        fallback = _clean_text(payload.get("display_name"))
        if fallback:
            add(fallback)
    if not parts:
        return None
    joined = ", ".join(parts)
    return joined[:400].rstrip(" ,")


def _with_nearest(result: dict[str, Any], latitude: float, longitude: float) -> dict[str, Any]:
    matched = result.get("city")
    if isinstance(matched, str) and matched in _CITY_CENTERS:
        return {
            **result,
            "city": matched,
            "nearest": False,
            "distance_km": _city_distance(matched, latitude, longitude),
        }
    city, km = nearest_city(latitude, longitude)
    return {**result, "city": city, "nearest": True, "distance_km": km}


def parse_nominatim(payload: object) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"resolved": False, "address": None, "city": None, "raw_city": None}
    data = cast(dict[str, Any], payload)
    raw_address = data.get("address")
    if not isinstance(raw_address, dict):
        return {"resolved": False, "address": None, "city": None, "raw_city": None}
    address = cast(dict[str, Any], raw_address)
    city, raw_city = _match_city(address)
    formatted = _format_address(data, address, city, raw_city)
    if not formatted and not city and not raw_city:
        return {"resolved": False, "address": None, "city": None, "raw_city": None}
    return {"resolved": True, "address": formatted, "city": city, "raw_city": raw_city}


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def reverse_geocode(
    latitude: float,
    longitude: float,
    *,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Return a clean street/area and matched Twiggy city without logging coordinates."""
    global _last_call
    key = (round(latitude, 4), round(longitude, 4))
    now = monotonic()
    with _lock:
        while _cache and next(iter(_cache.values()))[0] <= now:
            _cache.popitem(last=False)
        cached = _cache.get(key)
        if cached is not None:
            if cached[0] > now:
                _cache.move_to_end(key)
                return dict(cached[1])
            _cache.pop(key, None)
        wait = _MIN_INTERVAL_S - (now - _last_call)
        if wait > 0 and client is None:
            sleep(wait)
        _last_call = monotonic()

    params = {
        "format": "jsonv2",
        "lat": f"{round(latitude, 5):.5f}",
        "lon": f"{round(longitude, 5):.5f}",
        "zoom": "18",
        "addressdetails": "1",
    }
    headers = {"User-Agent": _USER_AGENT, "Accept-Language": "en"}
    empty = {"resolved": False, "address": None, "city": None, "raw_city": None}
    try:
        if client is not None:
            resp = client.get(_URL, params=params, headers=headers, timeout=5.0)
        else:
            with httpx.Client(trust_env=False, follow_redirects=False, timeout=5.0) as owned:
                resp = owned.get(_URL, params=params, headers=headers)
        if resp.status_code != 200:
            return _with_nearest(empty, latitude, longitude)
        result = _with_nearest(parse_nominatim(resp.json()), latitude, longitude)
    except (httpx.HTTPError, ValueError):
        return _with_nearest(empty, latitude, longitude)

    if result["resolved"]:
        with _lock:
            _cache[key] = (monotonic() + _CACHE_TTL_S, dict(result))
            _cache.move_to_end(key)
            while len(_cache) > _CACHE_MAX:
                _cache.popitem(last=False)
    return result
