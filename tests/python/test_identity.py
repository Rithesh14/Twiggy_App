import hashlib
import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import time
from uuid import uuid4

import pytest
from conftest import AUTH, ORIGIN, RUNTIME
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from apps.api.application import create_app
from apps.api.config import Settings
from apps.api.db.connection import runtime_engine
from apps.api.db.identity import IdentityStore

pytestmark = pytest.mark.integration
VALID = {"city": "Pune", "allergens": ["Groundnut", "Tree nuts"], "diet": "veg", "budget": 500.29}
DELIVERY = {**VALID, "address": "Unit 12", "latitude": 18.25, "longitude": 73.1}
COOKIE = "twiggy_session"


def configuration(origin: str = ORIGIN) -> Settings:
    return Settings.model_validate(
        {
            "database_url": RUNTIME,
            "supabase_auth_url": AUTH,
            "supabase_public_key": "standalone-local-auth",
            "web_origin": origin,
            "log_level": "silent",
        }
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(configuration()), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        yield c


def account() -> dict[str, str]:
    return {"email": f"local-{uuid4()}@twiggy.example", "password": "Fixture password 2026!"}


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def test_reference_samples(client: TestClient):
    for case in json.loads(Path(__file__).with_name("phase4.json").read_text()):
        r = client.request(case["method"], case["path"], json=case.get("body"))
        assert r.status_code == case["status"] and r.json() == case["result"]
        assert r.headers["cache-control"] == "no-store"
    assert client.get("/mcp").status_code == 401


def test_supabase_accounts_profile_rotation_and_logout(client: TestClient, owner: Engine):
    user = account()
    assert (
        client.post(
            "/api/auth/signup", json=user, headers={"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    r = client.post("/api/auth/signup", json=user)
    assert r.status_code == 200 and r.json() == {"authenticated": True}
    assert (
        "httponly" in r.headers["set-cookie"].lower()
        and "samesite=strict" in r.headers["set-cookie"].lower()
    )
    a = client.cookies[COOKIE]
    assert client.get("/api/profile").json() is None
    r = client.put("/api/profile", json=DELIVERY)
    assert r.json() == {
        **DELIVERY,
        "locationSource": "address",
        "allergens": ["peanut", "tree_nut"],
    }
    assert client.get("/api/profile").json() == r.json()
    assert client.put("/api/profile", json={**DELIVERY, "userId": "injected"}).status_code == 400
    assert client.get("/api/profile?actor=another").status_code == 400
    assert client.post("/api/auth/login", json={**user, "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json=user).status_code == 200
    b = client.cookies[COOKIE]
    assert a != b
    with owner.connect() as db:
        assert db.scalar(
            text("select revoked_at is not null from twiggy.credentials where digest=:d"),
            {"d": digest(a)},
        )
    assert client.get("/api/profile").json() == r.json()
    assert client.post("/api/auth/logout", headers={"Origin": "null"}).status_code == 403
    assert client.get("/api/auth/session").json() == {"authenticated": True}
    assert client.post("/api/auth/logout").status_code == 204
    assert COOKIE not in client.cookies
    client.cookies.set(COOKIE, b)
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/auth/session").json() == {"authenticated": False}


def test_https_cookie():
    url = "https://twiggy.example"
    with TestClient(create_app(configuration(url)), base_url=url) as c:
        u = account()
        assert c.post("/api/auth/signup", json=u).status_code == 403
        r = c.post("/api/auth/signup", json=u, headers={"Origin": url})
        assert r.status_code == 200
        cookie = r.headers["set-cookie"]
        assert cookie.startswith("__Host-twiggy_session=")
        assert "; Secure" in cookie and "Domain=" not in cookie and "Path=/" in cookie


@pytest.mark.parametrize("city", ["Pune", "Bengaluru", "Mumbai", "Chennai", "Delhi", "Hyderabad"])
@pytest.mark.parametrize("diet", ["veg", "jain", "nonveg", "eggetarian"])
def test_profiles(client: TestClient, owner: Engine, city: str, diet: str):
    r = client.post("/api/eval/token", json={**VALID, "city": city, "diet": diet})
    assert r.status_code == 200 and list(r.json()) == ["token"]
    token = r.json()["token"]
    assert len(token) == 43
    with owner.connect() as db:
        row = db.execute(
            text("""select u.kind,p.city,p.diet,p.allergens::text,p.budget_paise,p.address,p.location_source,
        c.revision,k.scope,extract(epoch from k.expires_at-now()) as remaining,
        p.latitude=(select round(percentile_cont(0.5) within group (order by latitude)::numeric,6)::float8
        from twiggy.restaurants where city=p.city) as median
        from twiggy.credentials k join twiggy.users u on u.id=k.user_id join twiggy.profiles p on p.user_id=u.id
        join twiggy.carts c on c.user_id=u.id where k.digest=:d"""),
            {"d": digest(token)},
        ).one()
        assert tuple(row[:9]) == (
            "evaluation",
            city,
            diet,
            "{peanut,tree_nut}",
            50029,
            None,
            "city_median",
            0,
            "mcp",
        )
        assert 86300 < row.remaining <= 86400 and row.median


@pytest.mark.parametrize(
    "bad",
    ["-1", "true", "1e-999", "-1e-999", "1.001", "500.29000000000000001", '"500"', "NaN", "1e999"],
)
def test_money(client: TestClient, bad: str):
    data = json.dumps(VALID).replace("500.29", bad)
    assert (
        client.post(
            "/api/eval/token", content=data, headers={"content-type": "application/json"}
        ).status_code
        == 400
    )


def test_logout_rejects_oversized_requests_before_revoking(client: TestClient):
    assert client.post("/api/auth/signup", json=account()).status_code == 200
    r = client.post(
        "/api/auth/logout", content=b" " * 17000, headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 413
    assert client.get("/api/auth/session").json() == {"authenticated": True}


def test_body_limit_and_throttle(client: TestClient):
    url = "/api/eval/token"
    assert (
        client.post(
            url, content=b" " * 17000, headers={"content-type": "application/json"}
        ).status_code
        == 413
    )
    assert (
        client.post(url, content="bad", headers={"content-type": "text/plain"}).status_code == 415
    )
    for _ in range(60):
        client.post(url, json={})
    assert client.post(url, json=VALID).status_code == 429


def test_concurrent_scopes_and_expiry(client: TestClient, owner: Engine):
    def mint(_: int) -> str:
        return client.post("/api/eval/token", json=VALID).json()["token"]

    with ThreadPoolExecutor(max_workers=4) as workers:
        tokens = list(workers.map(mint, range(4)))
    engine = runtime_engine(RUNTIME)
    try:
        store = IdentityStore(engine)
        actors = [store.resolve_bearer("Bearer " + t) for t in tokens]
        assert len(set(actors)) == 4 and all(actors)
        assert store.resolve_session(tokens[0]) is None
        assert store.resolve_bearer(tokens[0]) is None
        with owner.begin() as db:
            db.execute(
                text("update twiggy.credentials set revoked_at=now() where digest=:d"),
                {"d": digest(tokens[0])},
            )
            db.execute(
                text(
                    "update twiggy.credentials set created_at=now()-interval '2 hours',expires_at=now()-interval '1 hour' where digest=:d"
                ),
                {"d": digest(tokens[1])},
            )
        for token in tokens[:2]:
            assert store.resolve_bearer("Bearer " + token) is None
        with engine.connect() as db:
            assert db.scalar(text("select count(*) from twiggy.profiles")) == 0
        client.cookies.set(COOKIE, tokens[2])
        assert client.get("/api/profile").status_code == 401
    finally:
        engine.dispose()


def test_expired_upstream_cannot_create_an_actor(owner: Engine):
    actor = uuid4()
    engine = runtime_engine(RUNTIME)
    try:
        store = IdentityStore(engine)
        assert store.mint_session(actor, int(time()) - 1, None) is None
        with owner.connect() as db:
            assert not db.scalar(
                text("select exists(select from twiggy.users where id=:actor)"), {"actor": actor}
            )
    finally:
        engine.dispose()


def test_atomic_rollback(client: TestClient, owner: Engine):
    def counts() -> tuple[int, ...]:
        with owner.connect() as db:
            return tuple(
                db.scalar(text(f"select count(*) from twiggy.{t}"))
                for t in ("users", "profiles", "carts", "credentials")
            )

    before = counts()
    with owner.begin() as db:
        db.execute(
            text("""create function twiggy.test_py_reject() returns trigger language plpgsql as $$
        begin raise exception 'fixture rejection'; end $$;
        create trigger test_py_reject before insert on twiggy.credentials for each row execute function twiggy.test_py_reject()""")
        )
    try:
        r = client.post("/api/eval/token", json=VALID)
        assert r.status_code == 503 and r.json() == {"error": "SERVICE_UNAVAILABLE"}
        assert counts() == before
    finally:
        with owner.begin() as db:
            db.execute(
                text(
                    "drop trigger test_py_reject on twiggy.credentials; drop function twiggy.test_py_reject()"
                )
            )
