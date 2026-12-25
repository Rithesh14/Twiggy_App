import json
from collections import OrderedDict
from decimal import Decimal, InvalidOperation
from time import monotonic
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .auth import Denied, authenticate
from .config import Settings
from .contracts import Confirmation, Evaluation, Input, Login, Profile, Signup
from .db.identity import IdentityStore, ProfileView


class Limits:
    """Per-peer, per-route fixed windows on the single ASGI event loop."""

    def __init__(self) -> None:
        self.windows: OrderedDict[tuple[str, str], tuple[float, int]] = OrderedDict()

    def check(self, r: Request, maximum: int, *, subject: str | None = None) -> None:
        now = monotonic()
        while self.windows and next(iter(self.windows.values()))[0] <= now:
            self.windows.popitem(last=False)
        key = (
            subject or (r.client.host if r.client else "unknown"),
            r.method + ":" + getattr(r.scope.get("route"), "path", r.scope["path"]),
        )
        end, n = self.windows.get(key, (now + 60, 0))
        if n >= maximum or (n == 0 and len(self.windows) >= 10000):
            raise Denied(429, "RATE_LIMITED")
        self.windows[key] = (end, n + 1)


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate object key")
    if "__proto__" in obj or "constructor" in obj:
        raise ValueError("Invalid object key")
    return obj


def _invalid_number(_: str) -> None:
    raise ValueError("Invalid number")


async def read_body(request: Request) -> bytes:
    raw = bytearray()
    async for block in request.stream():
        if len(raw) + len(block) > 16 * 1024:
            raise Denied(413, "INVALID_REQUEST")
        raw.extend(block)
    return bytes(raw)


async def read_json(request: Request, *, optional: bool = False) -> object:
    raw = await read_body(request)
    if optional and not raw:
        return None
    types = request.headers.getlist("content-type")
    if len(types) != 1 or types[0].split(";")[0].strip().lower() != "application/json":
        raise Denied(415, "INVALID_REQUEST")
    return decode(raw)


def decode(raw: bytes) -> object:
    try:
        return json.loads(
            raw.decode(),
            parse_float=Decimal,
            parse_constant=_invalid_number,
            object_pairs_hook=_object,
        )
    except (InvalidOperation, ValueError, RecursionError):
        raise Denied(400, "INVALID_REQUEST") from None


async def parse[T: Input](request: Request, model: type[T], error: str) -> T:
    try:
        return model.model_validate(await read_json(request))
    except ValidationError:
        raise Denied(400, error) from None


def register_accounts(app: FastAPI, settings: Settings, store: IdentityStore) -> None:
    origin = settings.web_origin
    url = settings.supabase_auth_url
    key = settings.supabase_public_key
    if not origin or not url or not key:
        raise ValueError("Missing account settings")
    secure = origin.startswith("https:")
    cookie = "__Host-twiggy_session" if secure else "twiggy_session"
    limits = Limits()

    def protect(r: Request, max_requests: int) -> None:
        limits.check(r, max_requests)
        if r.headers.getlist("origin") != [origin]:
            raise Denied(403, "ORIGIN_DENIED")

    async def login(r: Request, data: Login | Confirmation) -> Response:
        identity = await run_in_threadpool(authenticate, url, key.get_secret_value(), data)
        if not identity:
            return JSONResponse({"authenticated": False}, status_code=202)
        session = await run_in_threadpool(
            store.mint_session,
            identity.actor,
            identity.expires,
            r.cookies.get(cookie),
            identity.first_name,
            identity.last_name,
        )
        if not session:
            raise Denied(401, "SESSION_EXPIRED")
        response = JSONResponse({"authenticated": True})
        response.set_cookie(
            cookie,
            session[0],
            max_age=session[1],
            path="/",
            secure=secure,
            httponly=True,
            samesite="strict",
        )
        return response

    @app.post("/api/auth/signup")
    async def signup(r: Request) -> Response:
        protect(r, 10)
        return await login(r, await parse(r, Signup, "INVALID_SIGNUP"))

    @app.post("/api/auth/login")
    async def password_login(r: Request) -> Response:
        protect(r, 15)
        return await login(r, await parse(r, Login, "INVALID_LOGIN"))

    @app.post("/api/auth/confirm")
    async def confirm(r: Request) -> Response:
        protect(r, 10)
        return await login(r, await parse(r, Confirmation, "INVALID_CODE"))

    @app.post("/api/auth/logout")
    async def logout(r: Request) -> Response:
        protect(r, 30)
        await read_json(r, optional=True)
        await run_in_threadpool(store.logout, r.cookies.get(cookie))
        response = Response(status_code=204)
        response.delete_cookie(cookie, path="/", secure=secure, httponly=True, samesite="strict")
        return response

    @app.get("/api/auth/session")
    async def session(r: Request) -> dict[str, bool]:
        limits.check(r, 120)
        actor = await run_in_threadpool(store.resolve_session, r.cookies.get(cookie))
        return {"authenticated": actor is not None}

    def profile_response(view: ProfileView | None) -> Response:
        if view is None:
            return JSONResponse(None)
        headers = {"X-Twiggy-Location": view.notice} if view.notice else {}
        if view.adjusted:
            headers["X-Twiggy-Location-Adjusted"] = "true"
        return JSONResponse(view.data, headers=headers)

    @app.get("/api/profile")
    async def profile(r: Request) -> Response:
        limits.check(r, 120)
        actor = await run_in_threadpool(store.resolve_session, r.cookies.get(cookie))
        if actor is None:
            raise Denied(401, "AUTHENTICATION_REQUIRED")
        if r.query_params:
            raise Denied(400, "INVALID_REQUEST")
        return profile_response(await run_in_threadpool(store.read_profile, actor))

    @app.put("/api/profile")
    async def save(r: Request) -> Response:
        protect(r, 30)
        actor = await run_in_threadpool(store.resolve_session, r.cookies.get(cookie))
        if actor is None:
            raise Denied(401, "AUTHENTICATION_REQUIRED")
        data = await parse(r, Profile, "INVALID_PROFILE")
        saved = await run_in_threadpool(store.save_profile, actor, data)
        if saved is None:
            raise Denied(503, "CATALOGUE_UNAVAILABLE")
        return profile_response(saved)

    @app.post("/api/eval/token")
    async def issue(r: Request) -> Response:
        limits.check(r, 60)
        if r.headers.getlist("origin") not in ([], [origin]):
            raise Denied(403, "ORIGIN_DENIED")
        if r.query_params:
            raise Denied(400, "INVALID_REQUEST")
        data = await parse(r, Evaluation, "INVALID_PROFILE")
        token = await run_in_threadpool(store.mint_evaluation, data)
        if not token:
            raise Denied(503, "CATALOGUE_UNAVAILABLE")
        return JSONResponse({"token": token})
