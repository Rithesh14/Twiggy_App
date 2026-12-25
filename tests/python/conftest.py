import os
import socket
import ssl
import subprocess
import sys
import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from apps.api.db.schema import city, restaurants
from apps.api.seed import seed

OWNER = "postgresql+psycopg://postgres:twiggy-test-owner@127.0.0.1:55432/postgres"
RUNTIME = "postgresql+psycopg://twiggy_test_app:twiggy-test-runtime@127.0.0.1:55432/postgres"
ORIGIN = "http://127.0.0.1:5173"
AUTH = "http://127.0.0.1:59999"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # Do not inherit an operator's database or provider when starting a test server.
    for name in (
        "DATABASE_URL",
        "MIGRATION_DATABASE_URL",
        "SUPABASE_AUTH_URL",
        "SUPABASE_PUBLIC_KEY",
        "WEB_ORIGIN",
        "PORT",
        "LOG_LEVEL",
        "GENIE_LIVE",
        "GENIE_GOOGLE_KEY",
        "GENIE_GOOGLE_MODEL",
        "TWIGGY_CONTAINER",
        "TWIGGY_SERVE_WEB",
        "TWIGGY_TRUSTED_PROXY",
    ):
        monkeypatch.delenv(name, raising=False)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--integration", action="store_true", help="Run tests against disposable local fixtures"
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if not config.getoption("--integration") and os.getenv("TWIGGY_PY_INTEGRATION") != "1":
        for item in items:
            if item.get_closest_marker("integration"):
                item.add_marker(pytest.mark.skip(reason="Needs local disposable Phase 4.5 stack"))


@pytest.fixture(scope="session", autouse=True)
def integration_stack(request: pytest.FixtureRequest) -> None:
    enabled = request.config.getoption("--integration") or os.getenv("TWIGGY_PY_INTEGRATION") == "1"
    if not enabled or not any(i.get_closest_marker("integration") for i in request.session.items):
        return
    with httpx.Client(trust_env=False, timeout=1) as client:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                if client.get(AUTH + "/health").is_success:
                    break
            except httpx.TransportError:
                pass
            time.sleep(0.25)
        else:
            pytest.fail("Start the disposable Docker Compose stack before integration tests.")

    # Bind maintenance to the disposable fixture even when the shell has hosted settings.
    with pytest.MonkeyPatch.context() as env:
        env.setenv("MIGRATION_DATABASE_URL", OWNER)
        command.upgrade(Config("alembic.ini"), "head")
    engine = create_engine(OWNER, hide_parameters=True)
    try:
        with engine.begin() as db:
            db.execute(
                text("""DO $$ BEGIN
                IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'twiggy_test_app') THEN
                    CREATE ROLE twiggy_test_app LOGIN PASSWORD 'twiggy-test-runtime';
                END IF;
                END $$""")
            )
            db.execute(text("GRANT twiggy_runtime TO twiggy_test_app"))
            if not os.getenv("CATALOGUE_DIR") and not db.scalar(
                text("select exists(select 1 from twiggy.restaurants)")
            ):
                centers = {
                    "Bengaluru": (12.97, 77.59),
                    "Chennai": (13.08, 80.27),
                    "Delhi": (28.61, 77.21),
                    "Hyderabad": (17.39, 78.49),
                    "Mumbai": (19.08, 72.88),
                    "Pune": (18.52, 73.85),
                }
                db.execute(
                    restaurants.insert(),
                    [
                        dict(
                            id=f"R{20 * index + n:03}",
                            name="Test kitchen",
                            city=name,
                            cuisine="Fixture",
                            latitude=centers[name][0],
                            longitude=centers[name][1],
                            rating=4.2,
                            open_hours="10:00-23:00",
                            is_open=True,
                            price_band=1,
                        )
                        for index, name in enumerate(city.enums)
                        for n in range(1, 21)
                    ],
                )
        if folder := os.getenv("CATALOGUE_DIR"):
            seed(engine, Path(folder))
    finally:
        engine.dispose()


@pytest.fixture
def owner() -> Iterator[Engine]:
    engine = create_engine(OWNER, hide_parameters=True)
    try:
        yield engine
    finally:
        engine.dispose()


@contextmanager
def serve(
    command: list[str],
    *,
    tls: ssl.SSLContext | None = None,
    extra_env: dict[str, str] | None = None,
) -> Generator[str]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"{'https' if tls else 'http'}://127.0.0.1:{port}"
    env = {
        **os.environ,
        "PORT": str(port),
        "GENIE_LIVE": "false",
        "TWIGGY_CLOCK_IST": "19:00",
        "UVICORN_PORT": str(port),
        "WEB_ORIGIN": ORIGIN,
        "LOG_LEVEL": "silent",
        "DATABASE_URL": RUNTIME.replace("+psycopg", ""),
        "SUPABASE_AUTH_URL": AUTH,
        "SUPABASE_PUBLIC_KEY": "standalone-local-auth",
    }
    if extra_env:
        env.update(extra_env)
    with subprocess.Popen(command, env=env) as process:
        try:
            with httpx.Client(trust_env=False, timeout=1, verify=tls or True) as client:
                deadline = time.monotonic() + 20
                while process.poll() is None and time.monotonic() < deadline:
                    try:
                        if client.get(base + "/healthz").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.1)
                else:
                    reason = (
                        "health check timed out after 20s"
                        if process.returncode is None
                        else f"exited with code {process.returncode}"
                    )
                    pytest.fail(f"Python fixture {reason}. Check the local stack.")
            yield base
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()


@pytest.fixture(scope="module")
def python_server() -> Iterator[str]:
    with serve([sys.executable, "-m", "apps.api"]) as url:
        yield url


@pytest.fixture(scope="module")
def servers(python_server: str) -> Iterator[tuple[str, str]]:
    # Separate workers and connection pools share only persisted state.
    with serve([sys.executable, "-m", "apps.api"]) as other:
        yield other, python_server


PROFILE = {
    "address": "Local block",
    "city": "Bengaluru",
    "diet": "veg",
    "allergens": ["milk"],
    "budget": 3000,
    "latitude": 12.9,
    "longitude": 77.6,
}


@pytest.fixture
def shop(owner: Engine, python_server: str) -> Iterator[httpx.Client]:
    with owner.begin() as db:
        db.execute(
            text("""insert into twiggy.dishes
        (id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price_paise, prep_minutes, rating)
        values
        ('D9501','R001','Test cumin','veg',true,4,'{}',13025,20,4.5),
        ('D9502','R001','Test cumin (Special)','veg',false,0,'{}',10000,12,5),
        ('D9503','R001','Test egg','egg',false,2,'{egg}',10000,12,5),
        ('D9504','R001','Test milk','veg',true,1,'{dairy}',10000,12,5),
        ('D9505','R001','Test big','veg',true,5,'{}',200000,12,5),
        ('D9506','R001','Test bigger','veg',true,3,'{}',200001,12,5),
        ('D9507','R002','Test other','veg',true,2,'{}',11000,10,4)""")
        )
    try:
        with httpx.Client(
            base_url=python_server, headers={"Origin": ORIGIN}, trust_env=False, timeout=15
        ) as client:
            user = {"email": f"local-{uuid4()}@twiggy.example", "password": "Local fixtures 2026!"}
            assert client.post("/api/auth/signup", json=user).status_code == 200
            assert client.put("/api/profile", json=PROFILE).status_code == 200
            yield client
    finally:
        with owner.begin() as db:
            db.execute(
                text("delete from twiggy.cart_lines where dish_id between 'D9501' and 'D9507'")
            )
            db.execute(text("delete from twiggy.dishes where id between 'D9501' and 'D9507'"))


def edit(c: httpx.Client, dish: str = "D9501", **fields: Any) -> dict[str, Any]:
    return c.patch("/api/cart", json={"dish_id": dish, **fields}).json()
