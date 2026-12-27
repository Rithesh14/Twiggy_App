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
        text = (
            "Hi can I have a can of Coke aur kuch hai kya" if "Roman" in prompt else "और कुछ है क्या"
        )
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
    hinglish = asyncio.run(google.transcribe("QUJD", "audio/webm", "hinglish"))
    assert hinglish == "Hi can I have a can of Coke aur kuch hai kya"
    hindi = asyncio.run(google.transcribe("QUJD", "audio/webm", "hi-IN"))
    assert hindi == "और कुछ है क्या"
    assert seen[0]["contents"][0]["parts"][1]["inlineData"] == {
        "mimeType": "audio/webm",
        "data": "QUJD",
    }
    assert seen[0]["generationConfig"]["temperature"] == 0
