"""Only turn traffic contributes to measured latency and business tool counts."""

import json
from time import perf_counter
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
        self.statuses: list[str] = []
        self.blocked = 0
        self.text = ""
        self.state: Data | None = None

    def consume(self, e: Data) -> None:
        if self.state is not None:
            raise ValueError("Events after final")
        if e["type"] == "tool":
            if e["turn_id"] != self.turn or e["name"] not in TOOLS or e["ms"] < 0:
                raise ValueError("Invalid trace")
            if e["status"] == "pending":
                self.calls.append(e["name"])
                if len(self.calls) > 6 or len(self.calls) != len(self.statuses) + 1:
                    raise ValueError("Trace count")
            else:
                if len(self.calls) != len(self.statuses) + 1 or self.calls[-1] != e["name"]:
                    raise ValueError("Orphan result")
                if e["status"] not in {
                    "finished",
                    "denied",
                    "second approval needed",
                    "unavailable",
                }:
                    raise ValueError("Unknown status")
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


def run_case(engine: Engine, base: str, c: Case, book: Catalogue, repeat: int) -> Data:
    review = Review(c, book)
    steps: list[Data] = []
    elapsed = 0.0
    first = None
    error = None
    state: Data = {}
    actor = None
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
                    steps.append(
                        dict(
                            action=action,
                            tools=stream.calls,
                            status=stream.statuses,
                            ms=round(ms, 2),
                        )
                    )
                if state["revision"] != payload["revision"] + 1:
                    raise ValueError("Turn revision")
                snapshot = observe(engine, actor, review.version, state, c, book)
                review.inspect(state, snapshot, stream.calls, action)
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
        provider_usd=0,
        **review.verdict(),
    )
