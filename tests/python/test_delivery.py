"""Delivery and opening-hour boundaries. No external routing or inference."""

import math
import sys
from typing import Any

import httpx
import pytest
from conftest import ORIGIN, PROFILE, serve
from sqlalchemy import Engine, text
from test_genie import state, turn

from apps.api.commerce.policy import open_at


def test_displayed_travel_uses_unrounded_estimate_only_when_prep_is_known():
    from apps.api.genie.controller import MENU_FORMAT, present

    # Both 2.39999 and 2.40001 km display as 2.400. The quoted ETA disambiguates.
    data: dict[str, Any] = dict(
        version=1,
        menu_format=MENU_FORMAT,
        options=[dict(distance_km=2.4, prep_minutes=22, eta_minutes=31, open_hours="10:00-23:00")],
    )
    offer = present(data, dict(version=1, items=[]), "19:00")["options"][0]
    assert offer["travel_minutes"] == 9
    # A slower existing dish may determine the total. Never subtract a single dish's prep.
    with_basket = present(data, dict(version=1, items=[{"dish_id": "D0002"}]), "19:00")
    assert "travel_minutes" not in with_basket["options"][0]
    assert "travel_minutes" not in data["options"][0]


@pytest.mark.parametrize("hours", ["10:00-10:00", "00:00-00:00", "00:00-24:00", "bad", None])
def test_ambiguous_or_bad_schedules_cannot_open(hours: str | None):
    assert not open_at({"open_hours": hours, "is_open": True}, 720)


@pytest.mark.parametrize(("km", "travel"), [(0, 0), (2.39999, 8), (2.4, 8), (2.40001, 9)])
def test_delivery_breakdown_before_rounding(km: float, travel: int):
    from apps.api.commerce.policy import estimate_delivery

    destination = dict(latitude=0, longitude=0, location_source="city_median")
    restaurant = dict(latitude=math.degrees(km / 6371), longitude=0)
    estimate = estimate_delivery(restaurant, destination, [12, 22, 12])
    assert estimate.distance_km == pytest.approx(km)
    assert estimate.location_source == "city_median"
    assert estimate.prep_minutes == 22
    assert estimate.travel_minutes == travel
    assert estimate.eta_minutes == 22 + travel


def test_clock_and_closing_labels_wrap_at_midnight():
    from apps.api.availability import clock_info, schedule

    assert clock_info("19:00") == {"fixed": True, "time": "19:00"}
    assert clock_info(None)["fixed"] is False
    window = schedule("18:00-02:00")
    assert window is not None
    assert window.status(18 * 60) == "Open · Closes at 02:00 tomorrow"
    assert window.status(119) == "Open · Closes at 02:00"
    assert window.status(120) == "Closed · Opens at 18:00"
    day = schedule("10:00-23:00")
    assert day and day.status(1380) == "Closed · Opens at 10:00 tomorrow"


def test_next_opening_ignores_disabled_invalid_and_other_city_kitchens():
    from apps.api.commerce.policy import next_opening

    rows: list[dict[str, Any]] = [
        dict(city="Pune", is_open=False, open_hours="01:30-11:00"),
        dict(city="Delhi", is_open=True, open_hours="01:45-11:00"),
        dict(city="Pune", is_open=True, open_hours="02:00-02:00"),
    ]
    assert next_opening(rows, "Pune", 60) is None
    rows.extend(
        dict(city="Pune", is_open=True, open_hours=h) for h in ["18:00-20:00", "10:00-22:00"]
    )
    assert next_opening(rows, "Pune", 60) == "10:00"
    assert next_opening(rows, "Pune", 1380) == "10:00 tomorrow"


@pytest.mark.integration
def test_move_delivery_point_rechecks_existing_basket_deadline(shop: httpx.Client, owner: Engine):
    with owner.connect() as db:
        lat, lon = db.execute(
            text("select latitude,longitude from twiggy.restaurants where id='R001'")
        ).one()

    def move(km: float) -> None:
        response = shop.put(
            "/api/profile",
            json={**PROFILE, "latitude": lat + math.degrees(km / 6371), "longitude": lon},
        )
        assert response.json()["locationSource"] == "address"

    move(2.99)
    offer = turn(shop, "show test cumin within 30 minutes")
    standard = next(d for d in offer["options"] if d["dish_id"] == "D9501")
    assert standard["eta_minutes"] == 30 and standard["distance_km"] == 2.99
    cart = shop.patch(
        "/api/cart", json={"dish_id": "D9501", "constraints": {"max_eta_minutes": 30}}
    ).json()["cart"]
    preview = shop.post("/api/orders/preview", json={}).json()
    assert preview["cart"]["eta_minutes"] == cart["eta_minutes"] == 30
    move(3.01)
    revised = state(shop)
    assert revised["cart"]["items"] == cart["items"]
    assert revised["cart"]["eta_minutes"] == 31 and not revised["cart"]["can_preview"]
    assert "ETA_EXCEEDED" in revised["cart"]["blockers"]
    assert not revised.get("options")
    assert shop.post("/api/orders/preview", json={}).json()["code"] == "ETA_EXCEEDED"
    assert (
        shop.post("/api/orders/place", json={"confirmation_id": preview["confirmation_id"]}).json()[
            "code"
        ]
        == "QUOTE_STALE"
    )


@pytest.mark.integration
def test_clock_is_server_owned_and_closure_crosses_processes(shop: httpx.Client):
    assert state(shop)["clock"] == {"fixed": True, "time": "19:00"}
    offers = turn(shop, "show test cumin")
    assert offers["options"]
    assert all("Closes at" in d["availability"] for d in offers["options"])
    assert all(d["distance_km"] >= 0 for d in offers["options"])
    assert "latitude" not in str(offers) and "longitude" not in str(offers)
    with serve([sys.executable, "-m", "apps.api"], extra_env={"TWIGGY_CLOCK_IST": "02:00"}) as url:
        with httpx.Client(
            base_url=url,
            headers={"Origin": ORIGIN},
            cookies=shop.cookies,
            trust_env=False,
            timeout=15,
        ) as closed:
            updated = state(closed)
            assert updated["clock"] == {"fixed": True, "time": "02:00"}
            assert not updated.get("options")
            reply = turn(closed, "show test cumin")
            assert "10:00 IST" in reply["reply"] and "open" in reply["reply"]
            assert not reply.get("options")
            assert not reply["cart"]["items"]
            assert closed.get("/api/restaurants", params={"clock": "19:00"}).status_code == 400
            assert shop.patch("/api/cart", json={"dish_id": "D9501"}).is_success
            preview = turn(shop, "checkout")
            assert preview["card"]
            denied = turn(closed, "yes", preview)
            assert "closed" in denied["reply"].lower() and "place_order" not in denied["calls"]
            assert "RESTAURANT_CLOSED" in denied["cart"]["blockers"]
            assert not denied.get("order") and not denied.get("card")
            removed = closed.patch("/api/cart", json={"dish_id": "D9501", "operation": "remove"})
            assert removed.json()["cart"]["items"] == []
