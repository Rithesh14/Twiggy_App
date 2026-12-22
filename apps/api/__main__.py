import uvicorn

from .application import create_app
from .config import Settings

if __name__ == "__main__":
    settings = Settings()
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
