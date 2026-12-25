import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from apps.api.application import create_app
from apps.api.config import Settings
from apps.api.contracts import Evaluation, Login, Profile, Signup
from apps.api.logs import request_record


def test_health_only():
    with TestClient(create_app(Settings())) as client:
        response = client.get("/healthz")
        assert response.json() == {"status": "ok"}
        assert response.headers["cache-control"] == "no-store"
        for path in ["/api/auth/session", "/api/profile", "/mcp", "/docs", "/openapi.json"]:
            assert client.get(path).status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"port": "1e3"},
        {"port": "0"},
        {"port": "65536"},
        {"log_level": "trace"},
        {"database_url": "postgres://user:canary@localhost/x"},
        {"web_origin": "https://web.example/path"},
        {"supabase_auth_url": "http://external.example"},
    ],
)
def test_rejects_bad_config_without_values(bad: dict[str, str]):
    with pytest.raises(ValidationError) as result:
        Settings.model_validate(bad)
    assert "canary" not in str(result.value)


def test_minimal_log_shape():
    record = request_record("POST", "/api/auth/login", 401, 10)
    assert set(record) == {"method", "route", "status", "duration_ms"}
    assert "canary" not in json.dumps(request_record("UNKNOWN", "/canary", 404, 7))


def test_request_logs_exclude_untrusted_fields(capfd: pytest.CaptureFixture[str]):
    with TestClient(create_app(Settings())) as client:
        response = client.post(
            "/canary?token=canary",
            json={"address": "canary", "password": "canary"},
            headers={"Authorization": "Bearer canary", "Cookie": "session=canary"},
        )
        assert response.status_code == 404
    out, err = capfd.readouterr()
    assert "canary" not in out + err
    assert json.loads(out)["route"] == "unknown"


@pytest.mark.parametrize(
    "email,password",
    [
        ("example@-host.test", "password"),
        ("example@host.test", "a" * 73),
        ("example@host.test", "\U0001f600" * 37),
    ],
)
def test_login_matches_reference_validation(email: str, password: str):
    with pytest.raises(ValidationError):
        Login(email=email, password=password)


@pytest.mark.parametrize(
    "password",
    ["abcde12@", "Rithesh12$", "Local23&", "Synthetic fixture 2026!"],
)
def test_signup_accepts_new_password_policy(password: str):
    signup = Signup(
        email="example@host.test",
        password=password,
        first_name="  Priya ",
        last_name="Sharma  ",
    )
    assert (signup.first_name, signup.last_name) == ("Priya", "Sharma")


@pytest.mark.parametrize(
    "password",
    [
        "abcdefghijkl",
        "abcdefg@",
        "abcdef12",
        "abcd123@",
        "abcde1@",
        "a" * 70 + "12@",
        "abcde12 ",
    ],
)
def test_signup_rejects_weak_or_oversized_passwords(password: str):
    with pytest.raises(ValidationError):
        Signup(email="example@host.test", password=password)


@pytest.mark.parametrize("bad_name", ["", "   ", "a\x00b", "x" * 81])
def test_signup_rejects_invalid_names(bad_name: str):
    with pytest.raises(ValidationError):
        Signup(email="example@host.test", password="abcde12@", first_name=bad_name)
    with pytest.raises(ValidationError):
        Signup(email="example@host.test", password="abcde12@", last_name=bad_name)


@pytest.mark.parametrize("key", ["  ", "x" * 4097])
def test_incomplete_key_configuration(key: str):
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {
                "database_url": "postgresql://localhost/db",
                "supabase_auth_url": "http://localhost:59999",
                "supabase_public_key": key,
                "web_origin": "https://example.org",
            }
        )


def test_secure_origin_is_canonical():
    settings = Settings.model_validate(
        {
            "database_url": "postgresql://localhost/db",
            "supabase_auth_url": "http://localhost:59999",
            "supabase_public_key": "fixture",
            "web_origin": "HTTPS://EXAMPLE.ORG:443/",
        }
    )
    assert settings.web_origin == "https://example.org"


@pytest.mark.parametrize("amount", ["0", "500.290", "2e2", "21474836.47"])
def test_exact_budget_and_aliases(amount: str):
    data = Evaluation(
        city="Pune",
        diet="veg",
        allergens=["Groundnut", "peanut", "Tree nuts"],
        budget=Decimal(amount),
    )
    assert data.allergens == ["peanut", "tree_nut"]
    assert data.paise == int(Decimal(amount) * 100)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "500",
        True,
        -1,
        Decimal("1e-999"),
        Decimal("500.29000000000000001"),
        Decimal("21474836.48"),
        Decimal("Infinity"),
    ],
)
def test_refuses_unsafe_budgets(bad: object):
    with pytest.raises(ValidationError):
        Evaluation.model_validate(dict(city="Pune", diet="veg", allergens=[], budget=bad))


def test_cannot_inject_actor_or_location_source():
    data = dict(
        city="Pune",
        diet="veg",
        allergens=[],
        budget=500,
        address="Local",
        latitude=18,
        longitude=73,
    )
    for extra in [
        {"userId": "foreign"},
        {"locationSource": "city_median"},
        {"longitude": 181},
        {"address": " "},
        {"address": "\U0001f600" * 201},
    ]:
        with pytest.raises(ValidationError):
            Profile.model_validate(data | extra)
