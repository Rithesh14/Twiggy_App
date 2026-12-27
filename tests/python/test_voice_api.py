import asyncio
import json
from typing import Any

import httpx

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
