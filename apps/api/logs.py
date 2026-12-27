import re

import structlog

_ROUTES = {
    "/healthz",
    "/readyz",
    "/api/profile",
    "/api/eval/token",
    "/api/restaurants",
    "/api/restaurants/{restaurant_id}/menu",
    "/api/cart",
    "/api/chat",
    "/api/voice/transcribe",
    "/api/groups",
    "/api/memory",
    "/api/events",
    "/mcp",
    *("/api/orders/" + s for s in ("preview", "place", "track", "cancel")),
    *("/api/auth/" + s for s in ("signup", "confirm", "login", "logout", "session")),
}
log = structlog.wrap_logger(
    structlog.PrintLogger(), processors=[structlog.processors.JSONRenderer()]
)


def request_record(method: str, route: str, status: int, duration_ms: int) -> dict[str, str | int]:
    if re.fullmatch(r"/api/restaurants/R[0-9]{3}/menu", route):
        route = "/api/restaurants/{restaurant_id}/menu"
    return {
        "method": method if method in {"GET", "POST", "PUT", "PATCH"} else "OTHER",
        "route": route if route in _ROUTES else "unknown",
        "status": status,
        "duration_ms": duration_ms,
    }
