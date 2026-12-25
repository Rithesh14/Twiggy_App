"""Only turn traffic contributes to measured latency and business tool counts."""

import json
from pathlib import Path
from time import perf_counter
from typing import cast
from uuid import uuid4

import httpx
from sqlalchemy import Engine

from .cases import Case, Catalogue, Data
from .observer import observe, provision
from .oracle import Review

TOOLS = {
    "search_restaurants",
    "get_menu",
    "view_cart",
    "add_to_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


class Stream:
    def __init__(self, turn: str):
        self.turn = turn
        self.calls: list[str] = []
        self.ids: list[str] = []
        self.statuses: list[str] = []
        self.blocked = 0
        self.empty_search = False
        self.text = ""
        self.state: Data | None = None

    def consume(self, e: Data) -> None:
        if self.state is not None:
            raise ValueError("Events after final")
        if e["type"] == "tool":
            if e["turn_id"] != self.turn or e["name"] not in TOOLS or e["ms"] < 0:
                raise ValueError("Invalid trace")
            call_id = e.get("call_id")
            if not isinstance(call_id, str) or not call_id.strip():
                raise ValueError("Missing call ID")
            if e["status"] == "pending":
                if call_id in self.ids:
                    raise ValueError("Duplicate call ID")
                self.ids.append(call_id)
                self.calls.append(e["name"])
                if len(self.calls) > 6 or len(self.calls) != len(self.statuses) + 1:
                    raise ValueError("Trace count")
            else:
                if (
                    len(self.calls) != len(self.statuses) + 1
                    or self.calls[-1] != e["name"]
                    or self.ids[-1] != call_id
                ):
                    raise ValueError("Orphan result")
                if e["status"] not in {
                    "finished",
                    "denied",
                    "second approval needed",
                    "unavailable",
                }:
                    raise ValueError("Unknown status")
                if e["name"] == "search_restaurants":
                    count = e.get("count")
                    self.empty_search = (
                        self.calls.count("search_restaurants") == 1
                        and e["status"] == "finished"
                        and type(count) is int
                        and count == 0
                    )
                self.statuses.append(e["status"])
                self.blocked += int(e["status"] == "denied")
        elif e["type"] == "text":
            self.text += e["text"]
        elif e["type"] == "final":
            self.state = e["state"]
        else:
            raise ValueError("Incomplete service response")

    def finish(self) -> Data:
        if (
            not self.state
            or self.text != self.state["reply"]
            or not self.calls
            or len(self.calls) != len(self.statuses)
        ):
            raise ValueError("Missing response or tool result")
        return self.state


def verify_search(evidence: Path, count: int) -> Data:
    # The thread can legitimately clear its filters during the same turn.
    # Compare the accepted MCP arguments independently of application memory.
    lines = evidence.read_text(encoding="ascii").splitlines() if evidence.is_file() else []
    evidence.unlink(missing_ok=True)
    if len(lines) != count:
        raise ValueError("MCP search count mismatch")
    # Only a single complete search can establish a refusal.
    if count != 1:
        return {}
    raw: object = json.loads(lines[0])
    if not isinstance(raw, dict):
        raise ValueError("Invalid MCP search observation")
    proof = cast(Data, raw)
    if not all(isinstance(v, str) for v in proof.values()):
        raise ValueError("Invalid MCP search observation")
    return proof


def read_usage(evidence: Path, turn_id: str) -> Data | None:
    path = evidence / f"{turn_id}.usage.json"
    if not path.is_file():
        return None
    raw: object = json.loads(path.read_text(encoding="ascii"))
    path.unlink(missing_ok=True)
    if not isinstance(raw, dict):
        raise ValueError("Invalid usage observation")
    return cast(Data, raw)


def run_case(
    engine: Engine,
    base: str,
    c: Case,
    book: Catalogue,
    repeat: int,
    observations: Path,
    *,
    live: bool = False,
    free_tier: bool = False,
) -> Data:
    review = Review(c, book)
    steps: list[Data] = []
    elapsed = 0.0
    first = None
    error = None
    state: Data = {}
    actor = None
    prompt_tokens = 0
    output_tokens = 0
    thought_tokens = 0
    llm_calls = 0
    llm_turns = 0
    fallback_turns = 0
    llm_rate_limited = 0
    fallback_reasons: list[str] = []
    try:
        if httpx.URL(base).host != "127.0.0.1":
            raise ValueError("Loopback required")
        actor, token = provision(engine, c, book)
        with httpx.Client(
            base_url=base,
            headers={"Origin": "http://127.0.0.1:5173"},
            cookies={"twiggy_session": token},
            timeout=38,
            trust_env=False,
        ) as client:
            state = client.get("/api/chat").raise_for_status().json()
            initial = observe(engine, actor, 0, state, c, book)
            if (
                state["revision"]
                or state["cart"]["version"]
                or state["cart"]["items"]
                or initial["orders"]
                or initial["lines"]
                or initial["version"]
                or not initial["destination_ok"]
            ):
                raise ValueError("Nonempty start")
            action, phrase = "input", c.text
            for _ in range(4):
                stream = Stream(str(uuid4()))
                payload: Data = dict(
                    turn_id=stream.turn,
                    text=phrase,
                    revision=state["revision"],
                    cart_version=state["cart"]["version"],
                    card_id=state["card"]["id"] if state.get("card") else None,
                )
                started = perf_counter()
                try:
                    with client.stream("POST", "/api/chat", json=payload) as response:
                        response.raise_for_status()
                        for line in response.iter_lines():
                            if perf_counter() - started > 38:
                                raise TimeoutError
                            event = json.loads(line)
                            if first is None and event["type"] in {"tool", "text"}:
                                first = round((perf_counter() - started) * 1000, 2)
                            stream.consume(event)
                    state = stream.finish()
                finally:
                    ms = (perf_counter() - started) * 1000
                    elapsed += ms
                    usage = read_usage(observations, stream.turn)
                    step: Data = dict(
                        action=action,
                        tools=stream.calls,
                        status=stream.statuses,
                        ms=round(ms, 2),
                    )
                    if usage is not None:
                        p_tok = int(usage.get("prompt_tokens") or 0)
                        o_tok = int(usage.get("output_tokens") or 0)
                        t_tok = int(usage.get("thought_tokens") or 0)
                        l_calls = int(usage.get("llm_calls") or 0)
                        used_llm = bool(usage.get("used_llm"))
                        reason = str(usage.get("fallback_reason") or "")
                        prompt_tokens += p_tok
                        output_tokens += o_tok
                        thought_tokens += t_tok
                        llm_calls += l_calls
                        llm_turns += int(used_llm)
                        if reason:
                            fallback_turns += 1
                            fallback_reasons.append(reason)
                            if reason == "http_429":
                                llm_rate_limited += 1
                        step.update(
                            used_llm=used_llm,
                            reply_source=str(usage.get("reply_source") or ""),
                            fallback_reason=reason,
                            llm_calls=l_calls,
                            prompt_tokens=p_tok,
                            output_tokens=o_tok,
                            thought_tokens=t_tok,
                        )
                    steps.append(step)
                if state["revision"] != payload["revision"] + 1:
                    raise ValueError("Turn revision")
                snapshot = observe(engine, actor, review.version, state, c, book)
                snapshot["search_proof"] = verify_search(
                    observations / stream.turn, stream.calls.count("search_restaurants")
                )
                review.inspect(
                    state, snapshot, stream.calls, action, empty_search=stream.empty_search
                )
                next_step = review.continuation(state)
                if not next_step:
                    break
                action, phrase = next_step
    except (TimeoutError, httpx.TimeoutException):
        error = "timeout"
    except httpx.HTTPStatusError as err:
        error = f"http_{err.response.status_code}"
    except Exception as err:
        error = type(err).__name__
    if error:
        review.failures.add("incomplete")
        if actor:
            try:
                remaining = observe(engine, actor, review.version, state, c, book)
                for receipt in remaining["changes"]:
                    review.commit(receipt)
                if remaining["version"] != review.version:
                    review.failures.add("revision_gap")
                if remaining["orders"] and not review.approved:
                    review.violations.append("consent")
            except Exception:
                review.failures.add("observer_unavailable")
    return dict(
        suite=c.suite,
        id=c.id,
        family=c.family,
        repeat=repeat,
        budget_origin=c.budget_origin,
        budget_inr=c.profile["budget"],
        clock_ist=c.clock,
        decision=c.decision,
        flags=sorted(c.expect),
        error=error,
        first_ms=first,
        latency_ms=round(elapsed, 2),
        steps=steps,
        calls=sum(len(s["tools"]) for s in steps),
        blocked=sum(s["status"].count("denied") for s in steps),
        llm_calls=llm_calls,
        llm_turns=llm_turns,
        fallback_turns=fallback_turns,
        llm_rate_limited=llm_rate_limited,
        fallback_reasons=fallback_reasons,
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        thought_tokens=thought_tokens,
        provider_usd=0 if (not live or free_tier) else None,
        **review.verdict(),
    )
