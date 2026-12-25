"""Local evaluation process only. Observe calls at the authenticated MCP receiver."""

import contextvars
import json
import os
import runpy
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx

import apps.api.genie.agent as agent_mod
from apps.api.delegation import Grant
from apps.api.genie.controller import Controller
from apps.api.genie.language import Google
from evals.evidence import search_proof


def main(folder: Path) -> None:
    db = urlsplit(os.environ["DATABASE_URL"])
    live = os.environ.get("GENIE_LIVE")
    if (db.hostname, db.port) != ("127.0.0.1", 55432):
        raise RuntimeError("Disposable fixture required")
    if live == "true":
        if os.environ.get("TWIGGY_ALLOW_LIVE_EVAL") != "1":
            raise RuntimeError("Explicit live eval authorization required")
    elif live != "false":
        raise RuntimeError("Disposable fixture required")
    consume = Grant.consume
    original_generate = Google.generate
    original_run_agent = agent_mod.run_agent
    active_usage: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
        "twiggy_eval_usage", default=None
    )

    def observe(grant: Grant, name: str, arguments: dict[str, Any]) -> bool:
        accepted = consume(grant, name, arguments)
        if accepted and name == "search_restaurants":
            # The evaluator reconciles the exact number of observations with the stream.
            with (folder / str(grant.turn)).open("a", encoding="ascii") as file:
                file.write(json.dumps(search_proof(arguments)) + "\n")
        return accepted

    async def traced_generate(
        self: Google, payload: dict[str, Any], *, client: httpx.AsyncClient | None = None
    ) -> dict[str, Any]:
        current = active_usage.get()
        if current is not None:
            current["llm_calls"] += 1
        data = await original_generate(self, payload, client=client)
        if current is not None:
            usage: dict[str, Any] = data.get("usageMetadata") or {}
            current["prompt_tokens"] += int(usage.get("promptTokenCount") or 0)
            current["output_tokens"] += int(usage.get("candidatesTokenCount") or 0)
            current["thought_tokens"] += int(usage.get("thoughtsTokenCount") or 0)
        return data

    async def traced_run_agent(ctrl: Controller, google: Google) -> tuple[str, bool]:
        stats: dict[str, Any] = {
            "prompt_tokens": 0,
            "output_tokens": 0,
            "thought_tokens": 0,
            "llm_calls": 0,
            "used_llm": False,
            "reply_source": "",
            "fallback_reason": "",
        }
        token = active_usage.set(stats)
        try:
            reply, used = await original_run_agent(ctrl, google)
            stats["used_llm"] = used
            return reply, used
        finally:
            active_usage.reset(token)
            stats["reply_source"] = str(ctrl.s.get("reply_source") or "")
            stats["fallback_reason"] = str(ctrl.s.get("fallback_reason") or "")
            (folder / f"{ctrl.turn.turn_id}.usage.json").write_text(
                json.dumps(stats), encoding="ascii"
            )

    with (
        patch.object(Grant, "consume", observe),
        patch.object(Google, "generate", traced_generate),
        patch.object(agent_mod, "run_agent", traced_run_agent),
    ):
        runpy.run_module("apps.api", run_name="__main__")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
