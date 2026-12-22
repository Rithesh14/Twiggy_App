FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM python:3.13.18-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7 AS base
WORKDIR /opt/twiggy
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

FROM base AS build
COPY --from=uv /uv /usr/local/bin/uv
COPY twiggy-release.zip /tmp/release.zip
RUN python -m zipfile -e /tmp/release.zip . && uv sync --frozen --no-dev --no-cache --no-python-downloads

FROM base
COPY --from=build /opt/twiggy /opt/twiggy
ENV PATH="/opt/twiggy/.venv/bin:$PATH" TWIGGY_SERVE_WEB=true TWIGGY_CONTAINER=true GENIE_LIVE=false PORT=3000
USER 10001:10001
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=7s --start-period=15s --retries=3 CMD ["python","-c","import os,urllib.request as u; u.build_opener(u.ProxyHandler({})).open('http://127.0.0.1:'+os.environ['PORT']+'/readyz',timeout=6).close()"]
CMD ["python", "-m", "apps.api"]
