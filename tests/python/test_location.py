from decimal import Decimal

import httpx
import pytest
from pydantic import ValidationError

from apps.api.location import (
    Coordinates,
    clear_cache,
    nearest_city,
    parse_nominatim,
    reverse_geocode,
)


def setup_function() -> None:
    clear_cache()


def test_coordinates_validation() -> None:
    assert (
        Coordinates.model_validate({"latitude": Decimal("12.97"), "longitude": 77.59}).latitude
        == 12.97
    )
    for bad in (
        {"latitude": True, "longitude": 77.59},
        {"latitude": "12.97", "longitude": 77.59},
        {"latitude": 91, "longitude": 77.59},
        {"latitude": 12.97, "longitude": -181},
        {"latitude": float("nan"), "longitude": 77.59},
        {"latitude": float("inf"), "longitude": 77.59},
        {"latitude": 12.97},
    ):
        with pytest.raises(ValidationError):
            Coordinates.model_validate(bad)


def test_parse_nominatim_matches_city_aliases_and_deduplicates() -> None:
    bengaluru = parse_nominatim(
        {
            "address": {
                "road": "Vittal Mallya Road",
                "neighbourhood": "Sampangirama Nagar",
                "suburb": "Sampangirama Nagar",
                "city": "Bengaluru",
                "postcode": "560027",
            }
        }
    )
    assert bengaluru == {
        "resolved": True,
        "address": "Vittal Mallya Road, Sampangirama Nagar, Bengaluru 560027",
        "city": "Bengaluru",
        "raw_city": "Bengaluru",
    }

    outside = parse_nominatim(
        {
            "address": {
                "road": "MG Road",
                "suburb": "Hampankatta",
                "city": "Mangaluru",
                "postcode": "575001",
            }
        }
    )
    assert outside == {
        "resolved": True,
        "address": "MG Road, Hampankatta, Mangaluru 575001",
        "city": None,
        "raw_city": "Mangaluru",
    }

    delhi = parse_nominatim(
        {
            "address": {
                "road": "Connaught Place",
                "state_district": "New Delhi",
                "state": "Delhi",
            }
        }
    )
    assert delhi["city"] == "Delhi"

    bombay = parse_nominatim({"address": {"city": "Bombay", "suburb": "Bandra West"}})
    assert bombay["city"] == "Mumbai"
    assert bombay["address"] == "Bandra West, Mumbai"


def test_nearest_city_and_reverse_geocode_fallback() -> None:
    panvel_city, panvel_km = nearest_city(18.9894, 73.1175)
    assert panvel_city == "Mumbai"
    assert 20 < panvel_km < 35

    noida_city, noida_km = nearest_city(28.5355, 77.3910)
    assert noida_city == "Delhi"
    assert 10 < noida_km < 30

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["user-agent"].startswith("TwiggyGenie/")
        if request.url.params["lat"] == "18.98940":
            return httpx.Response(
                200,
                json={"address": {"town": "Panvel", "postcode": "412026"}},
            )
        if request.url.params["lat"] == "13.00000":
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={"address": {"road": "MG Road", "city": "Bangalore", "postcode": "560001"}},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    try:
        first = reverse_geocode(12.97161, 77.59461, client=client)
        second = reverse_geocode(12.97162, 77.59462, client=client)
        assert first == second
        assert first["city"] == "Bengaluru"
        assert first["nearest"] is False
        assert calls == 1

        panvel = reverse_geocode(18.9894, 73.1175, client=client)
        assert panvel["resolved"] is True
        assert panvel["address"] == "Panvel 412026"
        assert panvel["city"] == "Mumbai"
        assert panvel["nearest"] is True
        assert panvel["raw_city"] == "Panvel"
        assert 20 < panvel["distance_km"] < 35

        failed = reverse_geocode(13.0, 77.59, client=client)
        assert failed["resolved"] is False
        assert failed["address"] is None
        assert failed["city"] == "Bengaluru"
        assert failed["nearest"] is True
        assert calls == 3
        # Failures must not be cached.
        reverse_geocode(13.0, 77.59, client=client)
        assert calls == 4
    finally:
        client.close()
