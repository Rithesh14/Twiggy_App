import uvicorn

from .application import create_app
from .config import Settings
from .logs import log

if __name__ == "__main__":
    settings = Settings()
    if settings.log_level in {"info", "debug"}:
        log.info(
            "startup",
            genie_live=settings.genie_live,
            db_enabled=settings.database_url is not None,
            serve_web=settings.twiggy_serve_web,
            clock_mode="fixed" if settings.twiggy_clock_ist else "current",
            trusted_proxy_set=settings.twiggy_trusted_proxy is not None,
        )
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0" if settings.twiggy_container else "127.0.0.1",
        port=settings.port,
        access_log=False,
        log_level="warning",
        proxy_headers=settings.twiggy_trusted_proxy is not None,
        forwarded_allow_ips=str(settings.twiggy_trusted_proxy)
        if settings.twiggy_trusted_proxy
        else "",
        timeout_graceful_shutdown=15,
        server_header=False,
    )
