"""Always inject a local HTTP transport, including in the authorized branch."""

import asyncio

import httpx
import pytest

from scripts.provider_check import check


@pytest.mark.parametrize("live,approved", [(False, False), (True, False), (False, True)])
def test_no_request_without_both_switches(
    monkeypatch: pytest.MonkeyPatch, live: bool, approved: bool
):
    monkeypatch.setenv("GENIE_LIVE", str(live))
    monkeypatch.setenv("GENIE_GOOGLE_MODEL", "fixture")
    monkeypatch.setenv("GENIE_GOOGLE_KEY", "secret-placeholder")

    def unexpected(_: httpx.Request) -> httpx.Response:
        pytest.fail("Unexpected request")

    assert asyncio.run(check(approved, httpx.MockTransport(unexpected))) == 2


@pytest.mark.parametrize("ok", [True, False])
def test_one_synthetic_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], ok: bool
):
    monkeypatch.setenv("GENIE_LIVE", "true")
    monkeypatch.setenv("GENIE_GOOGLE_MODEL", "fixture")
    monkeypatch.setenv("GENIE_GOOGLE_KEY", "secret-placeholder")
    calls: list[bytes] = []

    def provider(req: httpx.Request) -> httpx.Response:
        calls.append(req.content)
        if not ok:
            return httpx.Response(429, text="sensitive-response")
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": '{"intent":"search","query":"dosa"}'}]}}
                ]
            },
        )

    assert asyncio.run(check(True, httpx.MockTransport(provider))) == (0 if ok else 1)
    assert len(calls) == 1 and b"dosa" in calls[0]
    output = capsys.readouterr()
    for marker in ("secret-placeholder", "sensitive-response", "dosa"):
        assert marker not in output.out + output.err
