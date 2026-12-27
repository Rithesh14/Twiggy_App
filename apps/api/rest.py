from uuid import UUID

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .accounts import Limits, read_json
from .auth import Denied
from .commerce.wire import Denial, query_fields
from .db.groups import Action, manage
from .db.identity import IdentityStore
from .db.memory import configure
from .db.orders import receipt_estimate
from .location import Coordinates, reverse_geocode
from .service import Commerce


def status(code: str) -> int:
    if code == "INVALID_REQUEST":
        return 400
    if code in {"NOT_FOUND", "ITEM_UNAVAILABLE"}:
        return 404
    if code in {
        "CART_CHANGED",
        "REQUEST_ID_CONFLICT",
        "CONFIRMATION_INVALID",
        "CONFIRMATION_EXPIRED",
        "QUOTE_STALE",
        "TOO_LATE_TO_CANCEL",
        "PROFILE_REQUIRED",
        "CART_RESTAURANT_MISMATCH",
        "ALREADY_MEMBER",
        "GROUP_FULL",
    }:
        return 409
    return 422


def register_rest(
    app: FastAPI, store: IdentityStore, service: Commerce, origin: str, cookie: str
) -> None:
    limits = Limits()

    async def session(r: Request) -> UUID:
        limits.check(r, 150)
        if r.method != "GET" and r.headers.getlist("origin") != [origin]:
            raise Denied(403, "ORIGIN_DENIED")
        actor = await run_in_threadpool(store.resolve_session, r.cookies.get(cookie))
        if not actor:
            raise Denied(401, "AUTHENTICATION_REQUIRED")
        if r.query_params:
            raise Denied(400, "INVALID_REQUEST")
        return actor

    @app.api_route("/api/memory", methods=["GET", "PUT"])
    async def memory(r: Request) -> Response:
        actor = await session(r)
        action = "read"
        if r.method == "PUT":
            data = await read_json(r)
            for choice in ("enable", "disable", "clear"):
                if data == {"action": choice}:
                    action = choice
                    break
            else:
                raise Denied(400, "INVALID_REQUEST")
        return JSONResponse(await run_in_threadpool(configure, store.engine, actor, action))

    @app.get("/api/orders/{order_id:uuid}/estimate")
    async def estimate(r: Request, order_id: UUID) -> Response:
        actor = await session(r)
        try:
            data = await run_in_threadpool(receipt_estimate, store.engine, actor, order_id)
            return JSONResponse(data, headers={"Cache-Control": "no-store"})
        except Denial as exc:
            raise Denied(status(exc.code), exc.code) from None

    @app.post("/api/location/reverse")
    async def reverse_location(r: Request) -> Response:
        actor = await session(r)
        limits.check(r, 15, subject=str(actor))
        try:
            coords = Coordinates.model_validate(await read_json(r))
        except ValidationError:
            raise Denied(400, "INVALID_REQUEST") from None
        data = await run_in_threadpool(reverse_geocode, coords.latitude, coords.longitude)
        return JSONResponse(data, headers={"Cache-Control": "no-store"})

    @app.post("/api/groups")
    async def group(r: Request) -> Response:
        actor = await session(r)
        try:
            action = Action.model_validate(await read_json(r))
            return JSONResponse(
                await run_in_threadpool(manage, store.engine, actor, action, service.minute)
            )
        except ValidationError:
            raise Denied(400, "INVALID_REQUEST") from None
        except Denial as exc:
            raise Denied(status(exc.code), exc.code) from None

    def endpoint(name: str):
        async def handle(r: Request) -> Response:
            limits.check(r, 120)
            if r.method != "GET" and r.headers.getlist("origin") != [origin]:
                raise Denied(403, "ORIGIN_DENIED")
            actor = await run_in_threadpool(store.resolve_session, r.cookies.get(cookie))
            if actor is None:
                raise Denied(401, "AUTHENTICATION_REQUIRED")
            try:
                if r.method == "GET":
                    data = query_fields(r.query_params.multi_items())
                    if name == "get_menu":
                        if "restaurant_id" in data:
                            raise Denial("INVALID_REQUEST")
                        data["restaurant_id"] = r.path_params["restaurant_id"]
                else:
                    if r.query_params:
                        raise Denial("INVALID_REQUEST")
                    data = await read_json(r)
                return JSONResponse(await run_in_threadpool(service.run, actor, name, data))
            except Denial as e:
                return JSONResponse({"ok": False, "code": e.code}, status_code=status(e.code))

        return handle

    for path, method, tool in [
        ("/api/restaurants", "GET", "search_restaurants"),
        ("/api/restaurants/{restaurant_id}/menu", "GET", "get_menu"),
        ("/api/cart", "GET", "view_cart"),
        ("/api/cart", "PATCH", "add_to_cart"),
        ("/api/orders/preview", "POST", "preview_order"),
        ("/api/orders/place", "POST", "place_order"),
        ("/api/orders/track", "POST", "track_order"),
        ("/api/orders/cancel", "POST", "cancel_order"),
    ]:
        app.add_api_route(path, endpoint(tool), methods=[method], name=tool)
