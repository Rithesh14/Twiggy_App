"""Operational checks for the single-origin release, using the disposable stack only."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest
from conftest import ORIGIN
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine, text
from test_identity import configuration

from apps.api.application import create_app
from apps.api.config import Settings


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("CATALOGUE_DIR"), reason="requires private catalogue")
def test_release_client_verifies_simulated_checkout(python_server: str):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.release_smoke",
            "--origin",
            python_server,
            "--exercise-orders",
        ],
        capture_output=True,
        text=True,
        timeout=50,
    )
    assert result.returncode == 0
    assert "CANCELLED" in result.stdout and "8 tools" in result.stdout
    assert all(
        s not in result.stdout + result.stderr
        for s in ("Bearer", "confirmation_id", "order_id", "token=")
    )


@pytest.mark.integration
def test_chat_discloses_processing_mode(shop: httpx.Client):
    assert shop.get("/api/chat").json().get("search_mode") == "local"


@pytest.mark.integration
def test_rate_limit_and_request_id_do_not_expose_credentials():
    with TestClient(create_app(configuration()), base_url=ORIGIN) as c:
        for _ in range(60):
            assert c.post("/api/eval/token", json={}).status_code == 400
        limited = c.post("/api/eval/token", json={})
        assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
        assert c.get("/healthz").status_code == 200


def test_liveness_is_not_ordering_readiness():
    with TestClient(create_app(Settings())) as client:
        assert client.get("/healthz").status_code == 200
        probe = client.get("/readyz")
        assert probe.status_code == 503
        assert probe.json() == {"status": "unavailable"}
        assert probe.headers["cache-control"] == "no-store"
        assert probe.headers["retry-after"] == "5"


def test_health_correlation_is_generated_locally(capfd: pytest.CaptureFixture[str]):
    with TestClient(create_app(Settings())) as client:
        a = client.get("/healthz", headers={"X-Request-ID": "client-canary"})
        b = client.get("/readyz")
        assert re.fullmatch("[0-9a-f]{32}", a.headers.get("x-request-id", ""))
        assert a.headers["x-request-id"] != b.headers["x-request-id"]
    output = capfd.readouterr().out
    assert "client-canary" not in output
    logs = [json.loads(line) for line in output.splitlines()]
    assert [r["request_id"] for r in logs] == [a.headers["x-request-id"], b.headers["x-request-id"]]
    assert logs[-1]["route"] == "/readyz"


@pytest.mark.parametrize(
    "bad",
    [
        {"twiggy_container": True},
        {"twiggy_trusted_proxy": "*"},
        {"twiggy_trusted_proxy": "0.0.0.0/0"},
        {"genie_google_key": "  ", "genie_google_model": "demo", "genie_live": True},
        {
            "genie_google_key": "secret-canary\nheader",
            "genie_google_model": "demo",
            "genie_live": True,
        },
    ],
)
def test_unsafe_settings_fail_closed(bad: dict[str, object]):
    with pytest.raises(ValidationError) as exc:
        Settings.model_validate(bad)
    assert "secret-canary" not in str(exc.value)


@pytest.mark.integration
def test_release_rejects_cross_origin_issuance_and_preflight():
    with TestClient(create_app(configuration()), base_url=ORIGIN) as c:
        for origin in ("null", "https://other.example"):
            headers = {"Origin": origin}
            assert c.post("/api/eval/token", headers=headers, json={}).status_code == 403
            pre = c.options(
                "/api/eval/token", headers={**headers, "Access-Control-Request-Method": "POST"}
            )
            assert (
                pre.status_code in (403, 405) and "access-control-allow-origin" not in pre.headers
            )
        assert c.post("/api/eval/token", json={}).status_code == 400
        assert c.post("/api/eval/token", headers={"Origin": ORIGIN}, json={}).status_code == 400


@pytest.mark.integration
def test_probe_refuses_incomplete_catalogue_and_recovers(owner: Engine):
    with TestClient(create_app(configuration()), base_url=ORIGIN) as c:
        r = c.get("/readyz")
        if not os.getenv("CATALOGUE_DIR"):
            assert r.status_code == 503
            return
        assert r.status_code == 200 and r.json() == {"status": "ready"}
        with owner.begin() as db:
            db.execute(text("alter table twiggy.shared_carts rename to shared_carts_offline"))
        try:
            assert c.get("/readyz").status_code == 503
            assert c.get("/healthz").status_code == 200
        finally:
            with owner.begin() as db:
                db.execute(text("alter table twiggy.shared_carts_offline rename to shared_carts"))
        assert c.get("/readyz").status_code == 200


def test_combined_archive_is_portable_and_reproducible(tmp_path: Path):
    out = tmp_path / "release.zip"
    web = tmp_path / "web"
    assets = web / "assets"
    assets.mkdir(parents=True)
    (web / "index.html").write_text(
        '<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg/%3E">'
        '<script type="module" src="/assets/index-abcd1234.js"></script><link rel="stylesheet" href="/assets/index-abcd1234.css">'
    )
    (assets / "index-abcd1234.js").write_text("console.log(1)")
    (assets / "index-abcd1234.css").write_text("body { color: navy }")
    cmd = [sys.executable, "-m", "scripts.build_release", "--web", str(web), "--output", str(out)]
    built = subprocess.run(cmd, capture_output=True, timeout=25)
    assert built.returncode == 0
    first = out.read_bytes()
    subprocess.run(cmd, check=True, timeout=25)
    assert out.read_bytes() == first
    with ZipFile(out) as z:
        assert "apps/web/dist/index.html" in z.namelist()
        assert "apps/api/application.py" in z.namelist()
        assert not any(name.startswith(("tests/", "evals/", ".local/")) for name in z.namelist())
        z.extractall(tmp_path / "app")
    check = """from fastapi.testclient import TestClient
from apps.api.application import create_app
with TestClient(create_app(),base_url="http://127.0.0.1") as c:
    html=c.get("/")
    assert html.status_code==200 and 'no-store' in html.headers['cache-control']
    assert "frame-ancestors 'none'" in html.headers['content-security-policy']
    assert "script-src 'self'" in html.headers['content-security-policy']
    assert "microphone=(self)" in html.headers['permissions-policy']
    assert "geolocation=(self)" in html.headers['permissions-policy']
    assert 'rel="icon"' in html.text and "data:image/svg+xml" in html.text
    assert c.get("/favicon.ico").status_code==204
    js=c.get("/assets/index-abcd1234.js")
    assert js.text=="console.log(1)" and 'immutable' in js.headers['cache-control']
    assert c.get("/assets/index-abcd1234.css").headers["content-type"].startswith("text/css")
    for url in ("/.env","/apps/api/application.py","/api/missing","/assets/other.js","/uv.lock"):
        assert c.get(url).status_code==404
    assert c.get("/",headers={"Host":"other.example"}).status_code in (400,403)
"""
    subprocess.run(
        [sys.executable, "-E", "-c", check],
        cwd=tmp_path / "app",
        check=True,
        timeout=30,
        env={**os.environ, "TWIGGY_SERVE_WEB": "true", "LOG_LEVEL": "silent"},
    )
    (assets / "secrets.map").write_text("do not release")
    assert subprocess.run(cmd, timeout=25, capture_output=True).returncode != 0
    assert out.read_bytes() == first
    (assets / "secrets.map").unlink()
    (web / "index.html").write_text('<script src="/assets/missing.js"></script>')
    assert subprocess.run(cmd, timeout=25, capture_output=True).returncode != 0
    assert out.read_bytes() == first
