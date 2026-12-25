"""The disposable provider auto-confirms. Cover the email exchange without sending mail."""

import json
from functools import partial
from time import time
from uuid import uuid4

import httpx
import pytest

from apps.api.auth import Denied, authenticate
from apps.api.contracts import Confirmation, Signup

URL = "https://auth.example/auth/v1"
CODE = Confirmation(email="fixture@twiggy.example", code="123456")


def test_confirmation_revalidates_with_provider(monkeypatch: pytest.MonkeyPatch):
    identity = uuid4()
    calls: list[str] = []
    user: dict[str, object] = {
        "id": str(uuid4()),
        "aud": "authenticated",
        "app_metadata": {},
        "user_metadata": {},
        "created_at": "2026-01-01T00:00:00Z",
    }
    expiry = int(time()) + 600

    def provider(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        assert request.headers["apikey"] == "fixture"
        if request.url.path == "/auth/v1/signup":
            body = json.loads(request.content)
            assert body["data"] == {"first_name": "Priya", "last_name": "Sharma"}
            return httpx.Response(200, json=user)
        if request.url.path == "/auth/v1/verify":
            data = json.loads(request.content)
            assert (data["type"], data["email"], data["token"]) == ("email", CODE.email, CODE.code)
            return httpx.Response(
                200,
                json={
                    "user": user,
                    "access_token": "test-access",
                    "refresh_token": "test-refresh",
                    "token_type": "bearer",
                    "expires_in": 600,
                    "expires_at": expiry,
                },
            )
        assert request.headers["authorization"] == "Bearer test-access"
        return httpx.Response(
            200,
            json={
                **user,
                "id": str(identity),
                "user_metadata": {"first_name": "Priya", "last_name": "Sharma"},
            },
        )

    monkeypatch.setattr(
        httpx, "Client", partial(httpx.Client, transport=httpx.MockTransport(provider))
    )
    signup = Signup(
        email=CODE.email,
        password="abcde12@",
        first_name="Priya",
        last_name="Sharma",
    )
    assert authenticate(URL, "fixture", signup) is None
    result = authenticate(URL, "fixture", CODE)
    assert result and result.actor == identity and result.expires == expiry
    assert (result.first_name, result.last_name) == ("Priya", "Sharma")
    assert calls == ["/auth/v1/signup", "/auth/v1/verify", "/auth/v1/user"]


@pytest.mark.parametrize("status,error", [(403, "INVALID_CODE"), (429, "RATE_LIMITED")])
def test_confirmation_denial(monkeypatch: pytest.MonkeyPatch, status: int, error: str):
    def provider(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"msg": "private-canary"})

    monkeypatch.setattr(
        httpx, "Client", partial(httpx.Client, transport=httpx.MockTransport(provider))
    )
    with pytest.raises(Denied) as result:
        authenticate(URL, "fixture", CODE)
    assert result.value.code == error and "private-canary" not in str(result.value)
