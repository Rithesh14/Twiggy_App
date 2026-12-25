"""Inspector CLI over a private, certificate-verified TLS listener on the Python API."""

import json
import os
import ssl
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import httpx
import pytest
from conftest import serve

CLI = "node_modules/@modelcontextprotocol/inspector/clients/launcher/build/index.js"
LAUNCH = """
import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
process.argv.push(...JSON.parse(readFileSync(0,"utf8")));
await import(pathToFileURL(process.argv[1]).href);
"""


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("TWIGGY_MCP_HTTPS") != "1", reason="needs local OpenSSL and Inspector"
)
def test_inspector_https():
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        cert, key, conf, settings = [
            folder / f for f in ("cert.pem", "key.pem", "client.json", "openssl.cnf")
        ]
        settings.write_text("[req]\ndistinguished_name=subject\n[subject]\n")
        subprocess.run(
            [
                "openssl",
                "req",
                "-config",
                str(settings),
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=127.0.0.1",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
                "-addext",
                "basicConstraints=critical,CA:TRUE",
                "-keyout",
                str(key),
                "-out",
                str(cert),
            ],
            check=True,
            capture_output=True,
            timeout=20,
        )
        tls = ssl.create_default_context(cafile=str(cert))
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "apps.api.application:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--no-access-log",
            "--no-proxy-headers",
            "--log-level",
            "warning",
            "--ssl-keyfile",
            str(key),
            "--ssl-certfile",
            str(cert),
        ]
        with serve(command, tls=tls) as url:
            r = httpx.post(
                url + "/api/eval/token",
                json={"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 500},
                verify=tls,
                trust_env=False,
            )
            assert r.status_code == 200
            conf.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "local": {
                                "type": "http",
                                "url": url + "/mcp",
                                "headers": {"Authorization": "Bearer " + r.json()["token"]},
                            }
                        }
                    }
                )
            )

            def run(*args: str, allow_tool_error: bool = False) -> dict[str, Any]:
                completed = subprocess.run(
                    [
                        "node",
                        "--input-type=module",
                        "-e",
                        LAUNCH,
                        CLI,
                        "--cli",
                        "--config",
                        str(conf),
                        "--server",
                        "local",
                        "--method",
                    ],
                    input=json.dumps(args),
                    text=True,
                    encoding="utf8",
                    env={**os.environ, "NODE_EXTRA_CA_CERTS": str(cert)},
                    capture_output=True,
                    check=False,
                    timeout=30,
                )
                if completed.returncode != 0 and not (
                    allow_tool_error and completed.returncode == 5
                ):
                    raise subprocess.CalledProcessError(
                        completed.returncode,
                        completed.args,
                        completed.stdout,
                        completed.stderr,
                    )
                return json.loads(completed.stdout)

            def invoke(name: str, *args: str) -> dict[str, Any]:
                extra = ["--tool-arg", *args] if args else []
                reply = run("tools/call", "--tool-name", name, *extra)
                result = reply["structuredContent"]
                assert result["ok"] and result == json.loads(reply["content"][0]["text"])
                return result

            assert (
                run("tools/list")["tools"]
                == json.loads(Path("docs/mcp-tools.json").read_text(encoding="utf8"))["tools"]
            )
            assert invoke("view_cart")["cart"]["version"] == 0
            if os.getenv("CATALOGUE_DIR"):
                # Independent SDK client against the same certificate-verified listener.
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "scripts.release_smoke",
                        "--origin",
                        url,
                        "--ca-file",
                        str(cert),
                        "--exercise-orders",
                    ],
                    check=True,
                    timeout=60,
                )
                assert invoke("search_restaurants", "limit=50")["restaurants"]
                dishes = invoke("get_menu", "restaurant_id=R001", "limit=50")["dishes"]
                assert any(d["dish_id"] == "D0001" and d["price"] == 343 for d in dishes)
                assert invoke("add_to_cart", "dish_id=D0001")["cart"]["total"] == 343
                denied = run(
                    "tools/call",
                    "--tool-name",
                    "place_order",
                    "--tool-arg",
                    "confirmation_id=forged-invalid-id",
                    allow_tool_error=True,
                )["structuredContent"]
                assert denied["ok"] is False and denied["code"] == "CONFIRMATION_INVALID"
                q = invoke("preview_order")
                placed = invoke("place_order", "confirmation_id=" + q["confirmation_id"])
                order = "order_id=" + placed["order"]["order_id"]
                assert invoke("track_order", order)["events"][0]["status"] == "PLACED"
                assert invoke("cancel_order", order)["order"]["status"] == "CANCELLED"
                if os.getenv("TWIGGY_REALTIME_ORDERS") == "1":
                    invoke("add_to_cart", "dish_id=D0001")
                    quote = invoke("preview_order")
                    second = invoke("place_order", "confirmation_id=" + quote["confirmation_id"])
                    selector = "order_id=" + second["order"]["order_id"]
                    deadline = time.monotonic() + 180
                    while time.monotonic() < deadline:
                        tracked = invoke("track_order", selector)
                        if tracked["order"]["status"] == "DELIVERED":
                            break
                        time.sleep(10)
                    else:
                        pytest.fail("The local order did not reach delivery in three minutes")
                    assert [e["status"] for e in tracked["events"]] == [
                        "PLACED",
                        "ACCEPTED",
                        "PREPARING",
                        "OUT_FOR_DELIVERY",
                        "DELIVERED",
                    ]
