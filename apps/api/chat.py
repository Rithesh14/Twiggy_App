"""Authenticated browser adapters for turns, snapshots and committed event replay."""

import asyncio
import json
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool as run

from .accounts import Limits, read_json
from .auth import Denied
from .config import Settings
from .db.identity import IdentityStore
from .db.threads import Threads
from .delegation import Delegations
from .genie.client import Data, Offline, Tools
from .genie.controller import Controller, Reply, Turn, present, require
from .genie.hinglish import SIGNAL, localize
from .genie.language import Google


def register_chat(
    app: FastAPI, settings: Settings, store: IdentityStore, grants: Delegations, cookie: str
) -> None:
    repo = Threads(store.engine)
    limits = Limits()
    google = (
        Google(settings.genie_google_key.get_secret_value(), settings.genie_google_model)
        if (settings.genie_live and settings.genie_google_key and settings.genie_google_model)
        else None
    )

    async def authorize(r: Request) -> tuple[UUID, str]:
        origin = r.headers.getlist("origin")
        if (origin or r.method == "POST") and origin != [settings.web_origin]:
            raise Denied(403, "ORIGIN_DENIED")
        session = r.cookies.get(cookie, "")
        actor = await run(store.resolve_session, session)
        if not actor:
            raise Denied(401, "AUTHENTICATION_REQUIRED")
        return actor, session

    @app.get("/api/chat")
    async def snapshot(r: Request) -> Data:
        limits.check(r, 120)
        actor, session = await authorize(r)
        state, cursor = await run(repo.snapshot, actor)
        tools = Tools(settings.port, grants, actor, session, uuid4(), lambda _: None)
        try:
            cart = require(await tools.call("view_cart", {}))["cart"]
            for key, previous in state.get("orders", {}).items():
                if previous["status"] in {"DELIVERED", "CANCELLED"}:
                    continue
                order = require(await tools.call("track_order", {"order_id": key}))["order"]
                state["orders"][key] = order
                if state["order"]["order_id"] == key:
                    state["order"] = order
            # Never combine a prior conversation revision with a new cart committed
            # by an in-flight turn in a different tab.
            current, _ = await run(repo.snapshot, actor)
            if current["revision"] != state["revision"]:
                raise Denied(409, "REFRESH_CHAT")
            return {
                **present(state, cart),
                "cursor": cursor,
                "search_mode": "google" if google else "local",
            }
        except (Reply, Offline):
            raise Denied(503, "MCP_UNAVAILABLE") from None

    @app.post("/api/chat")
    async def submit(r: Request) -> StreamingResponse:
        limits.check(r, 180)
        actor, session = await authorize(r)
        limits.check(r, 30, subject=str(actor))
        try:
            turn = Turn.model_validate(await read_json(r))
            turn.text.encode("utf8")
            if not turn.text.strip() or "\0" in turn.text or r.query_params:
                raise ValueError
        except (ValidationError, ValueError):
            raise Denied(400, "INVALID_TURN") from None

        state = await run(repo.begin, actor, turn.turn_id, turn.revision)
        queue = asyncio.Queue[Data | None]()
        emit = queue.put_nowait
        tools = Tools(settings.port, grants, actor, session, turn.turn_id, emit)

        async def save() -> None:
            await run(repo.save, actor, turn.turn_id, state, False)

        controller = Controller(tools, state, turn, save, google)

        async def process() -> None:
            try:
                try:
                    async with asyncio.timeout(32):
                        reply = await controller.run()
                except Reply as denial:
                    reply = str(denial)
                except (Offline, TimeoutError):
                    state["card"] = None
                    await run(repo.save, actor, turn.turn_id, state, True)
                    emit({"type": "error", "code": "MCP_UNAVAILABLE"})
                    return
                if not controller.cart:
                    await run(repo.save, actor, turn.turn_id, state, True)
                    emit({"type": "error", "code": "PROFILE_REQUIRED"})
                    return
                if SIGNAL.search(turn.text.lower()):
                    state["hinglish"] = True
                elif turn.text.lower().startswith(("show ", "find ", "order ", "get me ")):
                    state["hinglish"] = False
                if state.get("hinglish"):
                    reply = localize(reply)
                if "?" in reply:
                    state["question"] = reply
                state.update(
                    version=controller.cart["version"], reply=reply, revision=turn.revision + 1
                )
                state["history"] = [*state.get("history", []), reply][-8:]
                await run(repo.save, actor, turn.turn_id, state, True)
                for index, word in enumerate(reply.split(" ")):
                    emit({"type": "text", "text": word if index == 0 else " " + word})
                    await asyncio.sleep(0.015)
                emit(
                    {
                        "type": "final",
                        "state": {
                            **present(state, controller.cart),
                            "search_mode": "google" if google else "local",
                        },
                    }
                )
            except Exception:
                emit({"type": "error", "code": "REFRESH_CHAT"})
            finally:
                emit(None)

        async def stream() -> AsyncIterator[str]:
            async with asyncio.TaskGroup() as group:
                group.create_task(process())
                while (event := await queue.get()) is not None:
                    yield json.dumps(event) + "\n"

        return StreamingResponse(
            stream(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
        )

    @app.get("/api/events")
    async def events(r: Request) -> StreamingResponse:
        limits.check(r, 40)
        actor, session = await authorize(r)
        raw = r.headers.get("last-event-id", r.query_params.get("after", "0"))
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 18:
            raise Denied(400, "INVALID_CURSOR")

        groups = r.query_params.getlist("groups")
        if groups and groups != ["1"]:
            raise Denied(400, "INVALID_REQUEST")

        async def listen() -> AsyncIterator[str]:
            previous: object = None
            cursor = int(raw)
            idle = 0
            yield "retry: 2000\n\n"
            while not await r.is_disconnected():
                if await run(store.resolve_session, session) != actor:
                    yield "event: expired\ndata: {}\n\n"
                    return
                if groups:
                    current = await run(repo.group_state, actor)
                    if previous != current:
                        previous = current
                        yield "event: groups\ndata: {}\n\n"
                batch = await run(repo.changes, actor, cursor)
                for event in batch:
                    cursor = event["id"]
                    yield f"id: {cursor}\ndata: {json.dumps(event)}\n\n"
                if not batch:
                    idle += 1
                    if idle % 12 == 0:
                        yield ": heartbeat\n\n"
                    await asyncio.sleep(1)

        return StreamingResponse(
            listen(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
        )
