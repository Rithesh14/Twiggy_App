"""Exercise two independent FastAPI processes against one disposable Phase 4 database."""

import json
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from conftest import ORIGIN, RUNTIME
from sqlalchemy import Engine, text

from apps.api.db.connection import runtime_engine
from apps.api.db.identity import IdentityStore

pytestmark = pytest.mark.integration
PROFILE = {
    "city": "Bengaluru",
    "diet": "veg",
    "allergens": ["milk"],
    "budget": 500.29,
    "latitude": 12.9,
    "longitude": 77.6,
    "address": "Unit 42",
}


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    with httpx.Client(headers={"Origin": ORIGIN}, trust_env=False) as c:
        yield c


def signup(client: httpx.Client, url: str) -> dict[str, str]:
    user = {"email": f"interop-{uuid4()}@twiggy.example", "password": "Synthetic fixture 2026!"}
    assert client.post(url + "/api/auth/signup", json=user).status_code == 200
    return user


def test_reference_responses(servers: tuple[str, str], client: httpx.Client):
    for sample in json.loads(Path(__file__).with_name("phase4.json").read_text()):
        for server in servers:
            response = client.request(
                sample["method"], server + sample["path"], json=sample.get("body")
            )
            assert response.status_code == sample["status"]
            assert response.json() == sample["result"]


@pytest.mark.parametrize("index", [0, 1])
def test_cookie_rotation_and_logout(servers: tuple[str, str], client: httpx.Client, index: int):
    first, second = servers[index], servers[1 - index]
    user = signup(client, first)
    previous = client.cookies["twiggy_session"]
    assert client.get(second + "/api/auth/session").json() == {"authenticated": True}
    expected = {**PROFILE, "allergens": ["dairy"], "locationSource": "address"}
    assert client.put(second + "/api/profile", json=PROFILE).json() == expected
    assert client.get(first + "/api/profile").json() == expected
    assert client.post(second + "/api/auth/login", json=user).status_code == 200
    current = client.cookies["twiggy_session"]
    assert current != previous
    assert (
        client.get(
            first + "/api/profile", headers={"Cookie": "twiggy_session=" + previous}
        ).status_code
        == 401
    )
    assert client.get(first + "/api/profile").json() == expected
    assert client.post(first + "/api/auth/logout").status_code == 204
    assert (
        client.get(
            second + "/api/profile", headers={"Cookie": "twiggy_session=" + current}
        ).status_code
        == 401
    )


def test_bearers_across_processes(servers: tuple[str, str], client: httpx.Client):
    first, second = servers
    engine = runtime_engine(RUNTIME)

    def tools(token: str) -> httpx.Response:
        return client.post(
            first + "/mcp",
            headers={
                "Accept": "application/json, text/event-stream",
                "Authorization": "Bearer " + token,
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )

    try:
        store = IdentityStore(engine)
        signup(client, second)
        assert tools(client.cookies["twiggy_session"]).status_code == 401
        client.cookies.clear()
        actors = set[str]()
        for url in servers:
            response = client.post(
                url + "/api/eval/token",
                json={"city": "Pune", "diet": "veg", "allergens": [], "budget": 600},
            )
            assert response.status_code == 200
            token = response.json()["token"]
            actor = store.resolve_bearer("Bearer " + token)
            assert actor is not None
            actors.add(str(actor))
            assert store.resolve_session(token) is None
            reply = tools(token)
            assert reply.status_code == 200 and "view_cart" in reply.text
        assert len(actors) == 2
    finally:
        engine.dispose()


def test_profile_change_invalidates_existing_quote(
    servers: tuple[str, str], client: httpx.Client, owner: Engine
):
    first, second = servers
    signup(client, first)
    with owner.begin() as db:
        db.execute(
            text("""insert into twiggy.dishes
            (id,restaurant_id,name,veg_type,jain_friendly,spice_level,allergens,price_paise,prep_minutes,rating)
            values ('D9601','R001','Interop rice','veg',true,1,'{}',11001,20,4)""")
        )
    try:
        assert client.put(first + "/api/profile", json=PROFILE).status_code == 200
        assert client.patch(first + "/api/cart", json={"dish_id": "D9601"}).status_code == 200
        preview = client.post(first + "/api/orders/preview", json={}).json()
        assert preview["ok"] and preview["cart"]["version"] == 1
        for budget in [100, 600]:
            assert (
                client.put(second + "/api/profile", json={**PROFILE, "budget": budget}).status_code
                == 200
            )
        cart = client.get(first + "/api/cart").json()["cart"]
        assert cart["version"] == 3 and cart["blockers"] == ["BUDGET_EXCEEDED"]
        result = client.post(
            first + "/api/orders/place", json={"confirmation_id": preview["confirmation_id"]}
        )
        assert result.json()["code"] == "QUOTE_STALE"
    finally:
        with owner.begin() as db:
            db.execute(text("delete from twiggy.cart_lines where dish_id='D9601'"))
            db.execute(text("delete from twiggy.dishes where id='D9601'"))
