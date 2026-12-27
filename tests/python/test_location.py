from decimal import Decimal

import httpx
import pytest
from pydantic import ValidationError

from apps.api.location import Coordinates, clear_cache, parse_nominatim, reverse_geocode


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


def test_reverse_geocode_caches_and_handles_failures() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["user-agent"].startswith("TwiggyGenie/")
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
        assert calls == 1

        failed = reverse_geocode(13.0, 77.59, client=client)
        assert failed == {"resolved": False, "address": None, "city": None, "raw_city": None}
        assert calls == 2
        # Failures must not be cached.
        reverse_geocode(13.0, 77.59, client=client)
        assert calls == 3
    finally:
        client.close()
