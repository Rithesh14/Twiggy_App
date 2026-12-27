"""Explicit loopback rehearsal. Requires a disposable, seeded, fixed-clock demo."""

import json
import time
from datetime import datetime
from uuid import uuid4

import httpx

from .release_smoke import milestone, require

ORIGIN = "http://127.0.0.1:3010"
STAGES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


def verify(client: httpx.Client) -> None:
    client.post(
        "/api/auth/signup",
        json={"email": f"stream-{uuid4()}@twiggy.example", "password": f"Local-{uuid4()}!2A"},
    ).raise_for_status()
    client.put(
        "/api/profile",
        json={
            "city": "Bengaluru",
            "address": "Local stream fixture",
            "use_city_estimate": True,
            "diet": "veg",
            "allergens": [],
            "budget": 500,
        },
    ).raise_for_status()
    initial = client.get("/api/chat").raise_for_status().json()
    require(
        initial["search_mode"] == "local" and initial["clock"] == {"fixed": True, "time": "19:00"}
    )
    require(initial["cart"]["items"] == [])
    cart = client.patch("/api/cart", json={"dish_id": "D0001"}).raise_for_status().json()["cart"]
    quote = (
        client.post("/api/orders/preview", json={"expected_version": cart["version"]})
        .raise_for_status()
        .json()
    )
    require(
        quote["cart"] == cart and cart["total"] == 343 and not quote["requires_second_confirmation"]
    )
    started = time.monotonic()
    result = (
        client.post(
            "/api/orders/place",
            json={"confirmation_id": quote["confirmation_id"], "request_id": str(uuid4())},
        )
        .raise_for_status()
        .json()
    )
    order = result["order"]["order_id"]
    cursor = initial["cursor"]
    seen: list[str] = []
    # Do not track or cancel until delivery. Only the worker can advance this order.
    for count in (2, 5):
        with client.stream("GET", "/api/events", headers={"Last-Event-ID": str(cursor)}) as stream:
            stream.raise_for_status()
            for line in stream.iter_lines():
                require(time.monotonic() - started < 185)
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[6:])
                require(event["id"] > cursor)
                cursor = event["id"]
                if event["kind"] != "order":
                    continue
                require(event["order_id"] == order and event["status"] == STAGES[len(seen)])
                seen.append(event["status"])
                milestone(STAGES[len(seen) - 1])
                if len(seen) == count:
                    break
        require(len(seen) == count)
        if count == 2:
            milestone("Disconnecting across the next transition")
            time.sleep(35)
    receipt = client.post("/api/orders/track", json={"order_id": order}).raise_for_status().json()
    require([e["status"] for e in receipt["events"]] == seen)
    dates = [datetime.fromisoformat(e["at"]) for e in receipt["events"]]
    require([(d - dates[0]).total_seconds() for d in dates] == [0, 15, 45, 90, 150])
    require(receipt["order"]["eta_minutes"] == 0)
    estimate = client.get(f"/api/orders/{order}/estimate").raise_for_status().json()
    require(
        estimate["prep_minutes"] + estimate["travel_minutes"]
        == cart["eta_minutes"]
        == estimate["eta_minutes"]
    )
    milestone("SSE replay, worker timing and frozen estimate verified")


if __name__ == "__main__":
    with httpx.Client(
        base_url=ORIGIN, headers={"Origin": ORIGIN}, trust_env=False, timeout=25
    ) as session:
        try:
            verify(session)
        except Exception:
            raise SystemExit("Local delivery stream check failed") from None
