"""Bounded client. The controller has no access to commerce internals or storage."""

import asyncio
import json
from collections.abc import Callable
from time import perf_counter
from typing import Any, Literal
from uuid import UUID

import httpx2
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, ConfigDict, Field

from ..delegation import Delegations, Grant

type Data = dict[str, Any]
type Emit = Callable[[Data], None]
type Replacement = tuple[str, str]

PURPOSE = {
    "view_cart": "Read current basket",
    "search_restaurants": "Find matching dishes",
    "get_menu": "Check alternatives",
    "add_to_cart": "Update basket",
    "preview_order": "Check prices and delivery",
    "place_order": "Submit approval",
    "track_order": "Check order progress",
    "cancel_order": "Request cancellation",
}


class DeliveryDetails(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    is_open: bool
    availability: str = Field(
        pattern=r"^(?:Open · Closes at (?:[01]\d|2[0-3]):[0-5]\d(?: tomorrow)?|Closed(?: · Opens at (?:[01]\d|2[0-3]):[0-5]\d(?: tomorrow)?)?)$"
    )
    open_hours: str | None = Field(
        default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d$"
    )
    prep_minutes: int | None = Field(default=None, ge=0)
    travel_minutes: int | None = Field(default=None, ge=0)
    distance_km: float | None = Field(default=None, ge=0)
    location_source: Literal["city_median", "address"] | None = None


class Offline(Exception):
    pass


class Tools:
    def __init__(
        self, port: int, grants: Delegations, actor: UUID, session: str, turn: UUID, emit: Emit
    ):
        self.url = f"http://127.0.0.1:{port}/mcp"
        self.grants = grants
        self.actor = actor
        self.session = session
        self.turn = turn
        self.emit = emit
        self.calls: set[str] = set()

    async def call(
        self,
        name: str,
        arguments: Data,
        *,
        replacement: Replacement | None = None,
        challenge: str | None = None,
    ) -> Data:
        signature = json.dumps([name, arguments], sort_keys=True)
        if name not in PURPOSE or signature in self.calls or len(self.calls) >= 6:
            raise Offline
        self.calls.add(signature)
        trace: Data = {
            "type": "tool",
            "turn_id": str(self.turn),
            "call_id": f"{self.turn}:{len(self.calls)}",
            "name": name,
            "purpose": PURPOSE[name],
        }
        self.emit({**trace, "status": "pending", "ms": 0})
        start = perf_counter()
        grant = Grant(self.actor, self.turn, self.session, name, arguments, replacement, challenge)
        key = self.grants.issue(grant)
        status = "unavailable"
        try:
            async with (
                asyncio.timeout(6),
                httpx2.AsyncClient(
                    headers={"authorization": key}, trust_env=False, timeout=5
                ) as http,
            ):
                transport = streamable_http_client(
                    self.url, http_client=http, terminate_on_close=False
                )
                async with Client(transport, mode="legacy") as sdk:
                    reply = await sdk.call_tool(name, arguments)
                    data = reply.structured_content
                    if not grant.used or not data or type(data.get("ok")) is not bool:
                        raise Offline
                    status = "finished" if data["ok"] else "denied"
                    if data.get("code") == "RECONFIRM_REQUIRED":
                        status = "second approval needed"
                    if data.get("code") == "SERVICE_UNAVAILABLE":
                        status = "unavailable"
                        raise Offline
                    if data["ok"]:
                        if name == "search_restaurants":
                            trace["count"] = sum(len(r["matches"]) for r in data["restaurants"])
                        if name == "get_menu":
                            trace["count"] = len(data["dishes"])
                    result = dict(data)
                    if extra := (reply.meta or {}).get("twiggy/delivery"):
                        details = DeliveryDetails.model_validate(extra).model_dump(
                            exclude_none=True
                        )
                        if name == "get_menu":
                            result["delivery"] = details
                        elif cart := result.get("cart"):
                            result["cart"] = {**cart, "delivery": details}
                    return result
        except Exception:
            raise Offline from None
        finally:
            self.grants.revoke(key)
            self.emit({**trace, "status": status, "ms": round(1000 * (perf_counter() - start))})
