from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.routing import Route

from .accounts import register_accounts
from .auth import Denied
from .chat import register_chat
from .config import Settings, allowed_hosts, valid_host
from .db.connection import ready, runtime_engine, verify_runtime
from .db.identity import IdentityStore
from .logs import log, request_record
from .mcp import McpEndpoint
from .rest import register_rest
from .service import Commerce
from .web import register_web
from .worker import WorkerHealth, order_worker


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = (
        runtime_engine(settings.database_url.get_secret_value()) if settings.database_url else None
    )

    worker: WorkerHealth | None = None

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        nonlocal worker
        try:
            if engine is None:
                yield
                return
            await run_in_threadpool(verify_runtime, engine)
            async with order_worker(engine, silent=settings.log_level == "silent") as health:
                worker = health
                yield
        finally:
            worker = None
            if engine is not None:
                await run_in_threadpool(engine.dispose)

    app = FastAPI(
        docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False, lifespan=lifespan
    )
    hosts = allowed_hosts(settings.web_origin)
    if settings.twiggy_serve_web:
        register_web(app)
    if engine is not None:
        store = IdentityStore(engine)
        register_accounts(app, settings, store)
        assert settings.web_origin
        cookie = (
            "__Host-twiggy_session"
            if settings.web_origin.startswith("https:")
            else "twiggy_session"
        )
        service = Commerce(engine, settings.twiggy_clock_ist)
        register_rest(app, store, service, settings.web_origin, cookie)
        endpoint = McpEndpoint(store, service, settings.web_origin)
        app.router.routes.append(Route("/mcp", endpoint))
        register_chat(app, settings, store, endpoint.grants, cookie)

    @app.exception_handler(Denied)
    async def denial(request: Request, exc: Exception) -> Response:
        assert isinstance(exc, Denied)
        request.state.denial = exc.code
        return JSONResponse({"error": exc.code}, status_code=exc.status)

    @app.middleware("http")
    async def boundary(request: Request, call_next: RequestResponseEndpoint) -> Response:
        started = perf_counter()
        request_id = uuid4().hex
        try:
            if (engine is not None or settings.twiggy_serve_web) and not valid_host(
                request.headers.getlist("host"), hosts
            ):
                request.state.denial = "HOST_DENIED"
                response = JSONResponse({"error": "HOST_DENIED"}, status_code=403)
            else:
                response = await call_next(request)
        except Exception:
            response = JSONResponse({"error": "SERVICE_UNAVAILABLE"}, status_code=503)
        response.headers["X-Request-ID"] = request_id
        if response.status_code in (429, 503):
            response.headers["Retry-After"] = "60" if response.status_code == 429 else "5"
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable"
            if getattr(request.state, "immutable", False) and response.status_code == 200
            else "no-store, no-transform"
            if request.scope["path"] == "/mcp"
            else "no-store"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if settings.log_level in {"info", "debug"} or (
            response.status_code >= 500 and settings.log_level != "silent"
        ):
            log.info(
                "http",
                request_id=request_id,
                denial=getattr(request.state, "denial", None),
                **request_record(
                    request.method,
                    request.scope["path"],
                    response.status_code,
                    round((perf_counter() - started) * 1000),
                ),
            )
        return response

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    def readiness() -> Response:
        if engine is not None and worker is not None and worker.healthy():
            try:
                if ready(engine):
                    return JSONResponse({"status": "ready"})
            except Exception:
                pass
        return JSONResponse({"status": "unavailable"}, status_code=503)

    return app
