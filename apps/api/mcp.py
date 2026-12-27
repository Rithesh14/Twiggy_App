"""One authenticated actor and one stateless SDK transport per HTTP request."""

import json
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

import mcp_types as types
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import Message, Receive, Scope, Send

from .accounts import Limits, decode, read_body
from .auth import Denied
from .commerce.wire import INPUTS, INTEGERS, MONEY, TOOLS, CityClosed, Data, Denial, checked
from .config import allowed_hosts, valid_host
from .db.identity import IdentityStore
from .delegation import Delegations, Grant
from .service import Commerce

MESSAGES = {
    "INVALID_ARGUMENTS": "Check the fields, quantities and constraints for this tool.",
    "FEATURE_UNAVAILABLE": "Preference history is unavailable.",
    "EMPTY": "Add an eligible dish before requesting a preview.",
    "CONFIRMATION_INVALID": "No active confirmation matches this request. Check existing receipts before starting again.",
    "CONFIRMATION_EXPIRED": "The preview expired. Request a fresh preview and approval.",
    "QUOTE_STALE": "The reviewed details have changed. Review a new preview before deciding.",
    "TOO_LATE_TO_CANCEL": "Preparation has started. Cancellation is unavailable.",
    "PROFILE_REQUIRED": "Complete a delivery profile first.",
    "NO_LOCATION": "A delivery point is required.",
    "NOT_FOUND": "The requested resource is unavailable.",
    "CITY_CONFLICT": "Choose a restaurant in the delivery city.",
    "RESTAURANT_CLOSED": "This restaurant is closed.",
    "ITEM_UNAVAILABLE": "Choose an available dish from the current menu.",
    "ALLERGEN_CONFLICT": "This selection contains an excluded allergen.",
    "DIET_CONFLICT": "This selection conflicts with the active diet.",
    "SAFETY_UNKNOWN": "The food labels could not be verified.",
    "SPICE_MISMATCH": "The spice level is outside the requested range.",
    "ETA_EXCEEDED": "The basket exceeds the delivery time limit.",
    "BUDGET_EXCEEDED": "The payable total exceeds the active budget.",
    "CART_RESTAURANT_MISMATCH": "Use the same restaurant for all items in the cart.",
    "DUPLICATE_LINE": "The replacement dish is already in the cart.",
    "QUANTITY_INVALID": "Choose a final quantity from 1 through 99.",
    "CART_CHANGED": "Read the current cart before editing again.",
    "REQUEST_ID_CONFLICT": "This request ID was already used for another operation.",
    "SERVICE_UNAVAILABLE": "The result could not be verified. Check the cart or track the order by request ID before taking further action.",
}
READS = {"search_restaurants", "get_menu", "view_cart", "track_order"}
DISCOVERY = [types.Tool.model_validate(t) for t in TOOLS]


def failure(code: str, retryable: bool = False) -> Data:
    return {
        "ok": False,
        "code": code,
        "message": MESSAGES.get(code, "The request was declined."),
        "retryable": retryable,
    }


def server_for(actor: UUID, service: Commerce, grant: Grant | None = None) -> Server[Any]:
    async def discover(
        _: ServerRequestContext[Any], params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=DISCOVERY)

    async def call(
        _: ServerRequestContext[Any], params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        name = params.name
        if name not in INPUTS:
            raise MCPError(types.INVALID_PARAMS, "Unknown tool")
        if grant and not grant.consume(name, params.arguments or {}):
            raise MCPError(types.INVALID_PARAMS, "Operation outside delegation")
        metadata: Data = {}
        try:
            data = await run_in_threadpool(
                service.run,
                actor,
                name,
                params.arguments or {},
                mcp=True,
                grant=grant,
                metadata=metadata,
            )
        except Denial as e:
            data = failure(e.code)
            if isinstance(e, CityClosed):
                data["message"] = "No kitchens are open in your city right now."
                if e.opening:
                    data["message"] += f" The next scheduled opening is at {e.opening} IST."
            checked(name, data)
        except Exception:
            data = checked(name, failure("SERVICE_UNAVAILABLE", name in READS))
        return types.CallToolResult(
            _meta=metadata
            if metadata and (data["ok"] or data.get("code") == "RECONFIRM_REQUIRED")
            else None,
            is_error=not data["ok"],
            structured_content=data,
            content=[
                types.TextContent(text=json.dumps(data, ensure_ascii=False, separators=(",", ":")))
            ],
        )

    return Server("twiggy-genie", version="0.4.5", on_list_tools=discover, on_call_tool=call)


def precise(obj: object) -> None:
    # The SDK parses JSON floats. Refuse a token that would round into a valid amount or quantity.
    if isinstance(obj, dict):
        for k, v in cast(Data, obj).items():
            if isinstance(v, Decimal) and k in INTEGERS | MONEY:
                if not v.is_finite() or Decimal(str(float(v))) != v:
                    raise Denied(400, "INVALID_REQUEST")
            precise(v)
    elif isinstance(obj, list):
        for value in cast(list[object], obj):
            precise(value)


class McpEndpoint:
    def __init__(self, store: IdentityStore, service: Commerce, origin: str):
        self.store = store
        self.grants = Delegations()
        self.service = service
        self.origin = origin
        self.limits = Limits()
        self.hosts = allowed_hosts(origin)
        self.security = TransportSecuritySettings(
            allowed_hosts=[entry for h in self.hosts for entry in (h, h + ":*")],
            allowed_origins=[origin],
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive)
        h = request.headers
        auth = h.getlist("authorization")
        grant = self.grants.resolve(auth[0]) if len(auth) == 1 else None
        if not grant:
            self.limits.check(request, 240)
        if not valid_host(h.getlist("host"), self.hosts):
            raise Denied(403, "HOST_DENIED")
        if h.getlist("origin") not in ([], [self.origin]):
            raise Denied(403, "ORIGIN_DENIED")
        actor: UUID | None = None
        if not grant:
            actor = (
                await run_in_threadpool(self.store.resolve_bearer, auth[0])
                if len(auth) == 1
                else None
            )
            if not actor:
                request.state.denial = "AUTHENTICATION_REQUIRED"
                await JSONResponse(
                    {"error": "AUTHENTICATION_REQUIRED"},
                    401,
                    headers={"WWW-Authenticate": "Bearer"},
                )(scope, receive, send)
                return
        if scope["query_string"] or scope.get("raw_path", b"/mcp") != b"/mcp":
            raise Denied(400, "INVALID_REQUEST")
        data: Any = None
        if request.method == "POST":
            if (
                len(h.getlist("content-type")) != 1
                or h.get("content-type", "").split(";")[0].lower().strip() != "application/json"
            ):
                raise Denied(415, "INVALID_REQUEST")
            raw = await read_body(request)
            data = decode(raw)
            if not isinstance(data, dict):
                raise Denied(400, "INVALID_REQUEST")
            try:
                precise(cast(Data, data))
            except RecursionError:
                raise Denied(400, "INVALID_REQUEST") from None
        else:
            raw = b""
        if grant:
            # Skip redundant DB session round-trips on the two pure JSON-RPC handshake calls
            # for an in-process single-use grant; tools/call always verifies the session live.
            handshake = (
                request.method == "POST"
                and isinstance(data, dict)
                and cast(Data, data).get("method") in {"initialize", "notifications/initialized"}
            )
            if handshake:
                actor = grant.actor
            else:
                actor = await run_in_threadpool(self.store.resolve_session, grant.session)
                if actor != grant.actor:
                    actor = None
            if not actor:
                request.state.denial = "AUTHENTICATION_REQUIRED"
                await JSONResponse(
                    {"error": "AUTHENTICATION_REQUIRED"},
                    401,
                    headers={"WWW-Authenticate": "Bearer"},
                )(scope, receive, send)
                return
        if actor is None:
            raise Denied(401, "AUTHENTICATION_REQUIRED")
        sent = False

        async def replay() -> Message:
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": raw, "more_body": False}

        manager = StreamableHTTPSessionManager(
            server_for(actor, self.service, grant),
            stateless=True,
            json_response=True,
            security_settings=self.security,
            max_request_body_size=16 * 1024,
        )
        async with manager.run():
            await manager.handle_request(scope, replay, send)
