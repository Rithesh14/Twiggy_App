import json
import subprocess
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import Engine, text

from apps.api.db.identity import digest

pytestmark = pytest.mark.integration


def bearer(client: httpx.Client) -> str:
    r = client.post(
        "/api/eval/token",
        json={"diet": "veg", "city": "Bengaluru", "budget": 3000, "allergens": ["milk"]},
    )
    assert r.status_code == 200
    return "Bearer " + r.json()["token"]


def send(
    c: httpx.Client, auth: str, name: str = "", args: dict[str, Any] | None = None
) -> httpx.Response:
    data: dict[str, Any] = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    if name:
        data.update(method="tools/call", params={"name": name, "arguments": args or {}})
    return c.post(
        "/mcp",
        headers={"accept": "application/json, text/event-stream", "authorization": auth},
        json=data,
    )


def call(c: httpx.Client, auth: str, name: str, **args: Any) -> dict[str, Any]:
    reply = send(c, auth, name, args)
    assert reply.status_code == 200
    body = reply.json()["result"]
    assert "twiggy/delivery" not in (body.get("_meta") or {})
    data = body["structuredContent"]
    assert json.loads(body["content"][0]["text"]) == data
    assert body.get("isError", False) is not data["ok"]
    return data


def test_boundary(shop: httpx.Client, owner: Engine):
    for method in ["GET", "POST", "DELETE"]:
        assert shop.request(method, "/mcp").status_code == 401
    auth = bearer(shop)
    headers = {
        "accept": "application/json, text/event-stream",
        "authorization": auth,
        "content-type": "application/json",
    }
    for key, value in [("origin", "null"), ("host", "other.example")]:
        assert shop.post("/mcp", headers={**headers, key: value}, json={}).status_code == 403
    assert shop.post("/mcp?x=1", headers=headers, json={}).status_code == 400
    assert shop.post("/mcp", headers=headers, json=[{}]).status_code == 400
    assert shop.post("/mcp", headers=headers, content=b"x" * 17000).status_code == 413
    assert (
        shop.post(
            "/mcp", headers={**headers, "content-type": "text/plain"}, content="bad"
        ).status_code
        == 415
    )
    assert shop.post("/mcp", headers=headers, content='{"__proto__":{}}').status_code == 400
    raw = '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"add_to_cart","arguments":{"dish_id":"D9501","quantity":1.00000000000000001}}}'
    assert shop.post("/mcp", headers=headers, content=raw).status_code == 400
    assert (
        shop.post(
            "/mcp",
            headers={**headers, "mcp-protocol-version": "1999-01-01"},
            json={"jsonrpc": "2.0", "method": "tools/list", "id": 1},
        ).status_code
        == 400
    )
    assert send(shop, "Bearer " + shop.cookies["twiggy_session"]).status_code == 401
    with owner.begin() as db:
        db.execute(
            text("update twiggy.credentials set revoked_at=now() where digest=:digest"),
            {"digest": digest(auth[7:])},
        )
    assert send(shop, auth).status_code == 401


def test_tools_and_isolation(shop: httpx.Client):
    auth = bearer(shop)
    response = send(shop, auth)
    assert response.status_code == 200
    assert (
        response.json()["result"]["tools"]
        == json.loads(Path("docs/mcp-tools.json").read_text(encoding="utf8"))["tools"]
    )
    assert send(shop, auth, "unknown").json()["error"]["code"] == -32602
    assert (
        call(shop, auth, "search_restaurants", prefer_usual=True)["code"] == "FEATURE_UNAVAILABLE"
    )
    found = call(shop, auth, "search_restaurants", query="Test cumin", min_spice_level=4)
    assert found["restaurants"][0]["matches"][0]["dish_id"] == "D9501"
    assert (
        call(shop, auth, "get_menu", restaurant_id="R001", query="Test cumin", max_spice_level=0)[
            "dishes"
        ][0]["price"]
        == 100
    )
    assert (
        call(shop, auth, "add_to_cart", dish_id="D9501", actor="canary")["code"]
        == "INVALID_ARGUMENTS"
    )
    assert (
        call(
            shop,
            auth,
            "add_to_cart",
            dish_id="D9501",
            constraints={"exclude_allergens": ["milk", "milk"]},
        )["code"]
        == "INVALID_ARGUMENTS"
    )
    assert call(shop, auth, "add_to_cart", dish_id="D9504")["code"] == "ALLERGEN_CONFLICT"
    cart = call(shop, auth, "add_to_cart", dish_id="D9501", quantity=1.0)["cart"]
    assert cart["version"] == 1 and call(shop, auth, "view_cart")["cart"] == cart
    other = bearer(shop)
    assert call(shop, other, "view_cart", cart_id=cart["cart_id"])["code"] == "NOT_FOUND"
    assert call(shop, other, "view_cart")["cart"]["items"] == []


def test_official_clients(shop: httpx.Client):
    # Read ephemeral credentials from stdin. Never put them on a command line.
    script = """
    import { Client, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";
    import { readFileSync } from "node:fs";
    import assert from "node:assert/strict";
    const { url, authorization } = JSON.parse(readFileSync(0,"utf8"));
    for (const [mode,version] of [["auto","2026-07-28"],["legacy","2025-11-25"]]) {
      const client=new Client({name:"twiggy-test",version:"1.0.0"},{versionNegotiation:{mode}});
      try {
        await client.connect(new StreamableHTTPClientTransport(new URL(url),{requestInit:{headers:{authorization}}}));
        assert.equal(client.getNegotiatedProtocolVersion(),version);
        assert.deepEqual((await client.listTools()).tools,JSON.parse(readFileSync("docs/mcp-tools.json","utf8")).tools);
        const result=await client.callTool({name:"view_cart",arguments:{}});
        assert.equal(result.structuredContent.cart.version,0);
        assert.deepEqual(JSON.parse(result.content[0].text),result.structuredContent);
      } finally { await client.close(); }
    }
    """
    subprocess.run(
        ["node", "--input-type=module", "-e", script],
        text=True,
        input=json.dumps({"url": str(shop.base_url.join("/mcp")), "authorization": bearer(shop)}),
        check=True,
        timeout=40,
    )


def test_mcp_checkout(shop: httpx.Client):
    auth, other = bearer(shop), bearer(shop)
    assert call(shop, auth, "preview_order")["code"] == "EMPTY"
    assert call(shop, auth, "add_to_cart", dish_id="D9506")["ok"]
    q = call(shop, auth, "preview_order")
    assert (
        call(shop, other, "place_order", confirmation_id=q["confirmation_id"])["code"]
        == "CONFIRMATION_INVALID"
    )
    renewal = call(shop, auth, "place_order", confirmation_id=q["confirmation_id"])
    assert renewal["code"] == "RECONFIRM_REQUIRED" and renewal["retryable"] is False
    order = call(
        shop, auth, "place_order", confirmation_id=renewal["confirmation_id"], request_id="stage2"
    )["order"]
    oid = order["order_id"]
    for name in ("track_order", "cancel_order"):
        assert call(shop, other, name, order_id=oid)["code"] == "NOT_FOUND"
    assert call(shop, auth, "track_order", order_id="request:stage2")["order"] == order
    assert call(shop, auth, "cancel_order", order_id=oid)["order"]["status"] == "CANCELLED"
