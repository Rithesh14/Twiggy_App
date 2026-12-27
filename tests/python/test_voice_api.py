import asyncio
import base64
import json
from typing import Any, cast
from uuid import uuid4

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from apps.api import chat as chat_module
from apps.api.config import Settings
from apps.api.db.identity import IdentityStore
from apps.api.delegation import Delegations
from apps.api.genie.language import Google


def test_google_transcribe_hinglish_and_hindi() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        seen.append(body)
        prompt = body["systemInstruction"]["parts"][0]["text"]
        text = "khane ke liye kuch hai kya" if "Roman" in prompt else "खाने के लिए कुछ है क्या"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "thinking...", "thought": True},
                                {"text": f"  {text}\n"},
                            ]
                        }
                    }
                ]
            },
        )

    google = Google("test-key", "test-model", transport=httpx.MockTransport(handler))
    hinglish = asyncio.run(google.transcribe("QUJD", "audio/wav", "hinglish"))
    assert hinglish == "khane ke liye kuch hai kya"
    hindi = asyncio.run(google.transcribe("QUJD", "audio/wav", "hi-IN"))
    assert hindi == "खाने के लिए कुछ है क्या"
    assert seen[0]["contents"][0]["parts"][0]["inlineData"] == {
        "mimeType": "audio/wav",
        "data": "QUJD",
    }
    prompt = seen[0]["systemInstruction"]["parts"][0]["text"]
    assert "can of Coke" not in prompt
    assert "empty string" in prompt
    assert "temperature" not in seen[0]["generationConfig"]
    assert seen[0]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"}


def test_google_transcribe_retries_low_thinking_and_handles_empty() -> None:
    levels: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        level = body["generationConfig"]["thinkingConfig"]["thinkingLevel"]
        levels.append(level)
        if level == "minimal":
            return httpx.Response(400, json={"error": {"message": "unsupported"}})
        return httpx.Response(200, json={"candidates": []})

    google = Google("test-key", "test-model", transport=httpx.MockTransport(handler))
    assert asyncio.run(google.transcribe("QUJD", "audio/wav", "hinglish")) == ""
    assert levels == ["minimal", "low"]


def test_voice_transcribe_route_handles_ok_empty_and_errors(monkeypatch: Any) -> None:
    responses: list[httpx.Response] = [
        httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "dosa dikha do"}]}}]},
        ),
        httpx.Response(200, json={"candidates": []}),
        httpx.Response(429, json={"error": {"message": "quota"}}),
    ]

    def handler(_request: httpx.Request) -> httpx.Response:
        return responses.pop(0)

    google = Google("test-key", "test-model", transport=httpx.MockTransport(handler))

    def make_google(_key: str, _model: str) -> Google:
        return google

    monkeypatch.setattr(chat_module, "Google", make_google)

    class StubStore:
        engine = object()

        def resolve_session(self, _token: str) -> Any:
            return actor

    actor = uuid4()
    app = FastAPI()
    settings = Settings(
        database_url=SecretStr("postgresql://stub:stub@127.0.0.1:5432/postgres"),
        supabase_auth_url="http://127.0.0.1:59999",
        supabase_public_key=SecretStr("stub-public-key"),
        web_origin="http://127.0.0.1:5173",
        genie_live=True,
        genie_google_key=SecretStr("test-key"),
        genie_google_model="test-model",
    )
    chat_module.register_chat(
        app,
        settings,
        cast(IdentityStore, StubStore()),
        Delegations(),
        "twiggy_session",
    )
    client = TestClient(app, cookies={"twiggy_session": "tok"})
    audio_b64 = base64.b64encode(b"RIFF" + b"\x00" * 512).decode()
    headers = {"Origin": "http://127.0.0.1:5173"}
    body = {"audio_b64": audio_b64, "mime_type": "audio/wav", "language": "hinglish"}

    ok = client.post("/api/voice/transcribe", json=body, headers=headers)
    assert ok.status_code == 200
    assert ok.json() == {"ok": True, "text": "dosa dikha do"}

    empty = client.post("/api/voice/transcribe", json=body, headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"ok": False, "reason": "empty"}

    failed = client.post("/api/voice/transcribe", json=body, headers=headers)
    assert failed.status_code == 200
    assert failed.json() == {"ok": False}
