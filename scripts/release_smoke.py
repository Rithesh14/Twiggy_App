"""Run against an authorized, seeded Twiggy simulation. Print only fixed milestones."""

import argparse
import asyncio
import logging
import ssl
from datetime import UTC, datetime
from time import monotonic
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import httpx2
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client

TOOLS = {
    "search_restaurants",
    "get_menu",
    "view_cart",
    "add_to_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def milestone(message: str) -> None:
    print(datetime.now(UTC).isoformat(timespec="seconds"), message, flush=True)


def require(ok: bool) -> None:
    if not ok:
        raise RuntimeError("Unexpected release behavior")


async def exercise(client: Client, wait: bool) -> None:
    async def call(name: str, **args: object) -> dict[str, Any]:
        result = await client.call_tool(name, args)
        data = result.structured_content
        if result.is_error or not data or data.get("ok") is not True:
            raise RuntimeError("Tool failed")
        return dict(data)

    names = [t.name for t in (await client.list_tools()).tools]
    require(len(names) == 8 and set(names) == TOOLS)
    initial = (await call("view_cart"))["cart"]
    require(initial["items"] == [] and initial["version"] == 0)
    milestone("8 tools and empty basket verified")
    require(bool((await call("search_restaurants", limit=50))["restaurants"]))
    menu = (await call("get_menu", restaurant_id="R001", limit=50))["dishes"]
    require(any(d["dish_id"] == "D0001" and d["price"] == 343 for d in menu))
    for cancel in [True, False] if wait else [True]:
        cart = (await call("view_cart"))["cart"]
        require(cart["items"] == [])
        cart = (
            await call(
                "add_to_cart",
                dish_id="D0001",
                expected_version=cart["version"],
                request_id=str(uuid4()),
            )
        )["cart"]
        review = await call("preview_order", expected_version=cart["version"])
        require(
            review["cart"] == cart
            and cart["total"] == 343
            and len(cart["items"]) == 1
            and cart["items"][0]["dish_id"] == "D0001"
            and cart["items"][0]["quantity"] == 1
            and not review["requires_second_confirmation"]
        )
        request = str(uuid4())
        placed = (
            await call("place_order", confirmation_id=review["confirmation_id"], request_id=request)
        )["order"]
        require(placed["total"] == 343 and placed["status"] == "PLACED")
        tracked = await call("track_order", order_id="request:" + request)
        require(tracked["order"]["order_id"] == placed["order_id"])
        milestone("PLACED and recovered by request key")
        if cancel:
            cancelled = await call("cancel_order", order_id=placed["order_id"])
            require(cancelled["order"]["status"] == "CANCELLED")
            tracked = await call("track_order", order_id=placed["order_id"])
            require(tracked["order"]["status"] == "CANCELLED")
            milestone("CANCELLED and read back")
        else:
            deadline = monotonic() + 180
            while tracked["order"]["status"] != "DELIVERED" and monotonic() < deadline:
                await asyncio.sleep(5)
                tracked = await call("track_order", order_id=placed["order_id"])
            require(
                [e["status"] for e in tracked["events"]]
                == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
            )
            milestone("DELIVERED with all five ordered events")


async def verify(origin: str, orders: bool, wait: bool, ca: str | None) -> None:
    url = urlsplit(origin)
    require(
        bool(url.hostname)
        and not (url.username or url.password or url.query or url.fragment or url.path)
        and (url.scheme == "https" or (url.scheme == "http" and url.hostname == "127.0.0.1"))
    )
    tls = ssl.create_default_context(cafile=ca)
    async with httpx.AsyncClient(base_url=origin, trust_env=False, verify=tls, timeout=10) as web:
        for path, status in (("/healthz", "ok"), ("/readyz", "ready")):
            reply = await web.get(path)
            require(reply.status_code == 200 and reply.json() == {"status": status})
        require((await web.post("/mcp", json={})).status_code == 401)
        milestone("Live and ready, anonymous MCP denied")
        if not orders:
            return
        response = await web.post(
            "/api/eval/token",
            json={"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 500},
        )
        require(response.status_code == 200 and set(response.json()) == {"token"})
        token = response.json()["token"]
        require(isinstance(token, str) and len(token) == 43)
    async with httpx2.AsyncClient(
        verify=tls, trust_env=False, timeout=10, headers={"Authorization": "Bearer " + token}
    ) as http:
        transport = streamable_http_client(
            origin + "/mcp", http_client=http, terminate_on_close=False
        )
        async with Client(transport, mode="auto") as client:
            await exercise(client, wait)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--origin", default="http://127.0.0.1:3010")
    parser.add_argument(
        "--exercise-orders",
        action="store_true",
        help="Approve one simulated D0001 order for INR 343 and cancel it",
    )
    parser.add_argument(
        "--wait-delivery",
        action="store_true",
        help="Approve a second identical simulation and wait for delivery",
    )
    parser.add_argument("--ca-file", help="Trusted CA for a local TLS rehearsal")
    args = parser.parse_args()
    if args.wait_delivery and not args.exercise_orders:
        parser.error("Delivery requires --exercise-orders")
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(
            verify(args.origin.rstrip("/"), args.exercise_orders, args.wait_delivery, args.ca_file)
        )
    except Exception:
        raise SystemExit(
            "Release check failed. Check the last milestone and service readiness before retrying."
        ) from None
