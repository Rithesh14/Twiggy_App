"""Authenticated browser adapters for turns, snapshots and committed event replay."""

import asyncio
import base64
import binascii
import json
from collections.abc import AsyncIterator
from contextlib import suppress
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool as run

from .accounts import Limits, decode, read_json
from .auth import Denied
from .availability import minute_ist
from .config import Settings
from .db.identity import IdentityStore
from .db.orders import recent_orders
from .db.threads import Threads
from .delegation import Delegations
from .genie.agent import run_agent
from .genie.client import Data, Offline, Tools
from .genie.controller import Controller, Reply, Turn, closed_menu, present, require
from .genie.hinglish import SIGNAL, localize
from .genie.language import Google
from .logs import log

_VOICE_MIMES = frozenset({"audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav"})
_MAX_VOICE_BODY = 1_100_000


class VoiceClip(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    audio_b64: str = Field(min_length=16, max_length=1_000_000)
    mime_type: str = Field(min_length=3, max_length=80)
    language: str = Field(pattern=r"^(hinglish|hi-IN)$")


def record_reply(state: Data, reply: str, activity: list[Data], user_text: str = "") -> None:
    # Older threads can predate activity tracking. Right-align those entries.
    history = state.get("history", [])
    past = state.get("activity", [])
    state["activity"] = [*([[]] * max(0, len(history) - len(past))), *past, activity][-8:]
    state["history"] = [*history, reply][-8:]
    state["reply"] = reply
    if user_text:
        dialog = state.get("dialog", [])
        state["dialog"] = [
            *dialog,
            {"role": "user", "text": user_text[:300]},
            {"role": "assistant", "text": reply[:500]},
        ][-10:]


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

    @app.post("/api/voice/transcribe")
    async def transcribe_voice(r: Request) -> JSONResponse:
        actor, _ = await authorize(r)
        limits.check(r, 30, subject=str(actor))
        if google is None:
            return JSONResponse(
                {"ok": False, "reason": "disabled"}, headers={"Cache-Control": "no-store"}
            )
        raw = bytearray()
        async for chunk in r.stream():
            if len(raw) + len(chunk) > _MAX_VOICE_BODY:
                raise Denied(413, "INVALID_REQUEST")
            raw.extend(chunk)
        types = r.headers.getlist("content-type")
        if len(types) != 1 or types[0].split(";")[0].strip().lower() != "application/json":
            raise Denied(415, "INVALID_REQUEST")
        try:
            clip = VoiceClip.model_validate(decode(bytes(raw)))
            audio = base64.b64decode(clip.audio_b64, validate=True)
        except (ValidationError, binascii.Error, ValueError):
            raise Denied(400, "INVALID_REQUEST") from None
        clean_mime = clip.mime_type.split(";", 1)[0].strip().lower()
        if clean_mime not in _VOICE_MIMES or not 256 <= len(audio) <= 750_000:
            raise Denied(400, "INVALID_REQUEST")
        started = asyncio.get_running_loop().time()
        try:
            text = await asyncio.wait_for(
                google.transcribe(clip.audio_b64, clean_mime, clip.language), timeout=10
            )
        except httpx.HTTPStatusError as exc:
            log("warn", "voice_transcribe_failed", status=exc.response.status_code)
            return JSONResponse({"ok": False}, headers={"Cache-Control": "no-store"})
        except (httpx.HTTPError, TimeoutError, KeyError, IndexError, TypeError, ValueError) as exc:
            log("warn", "voice_transcribe_failed", reason=type(exc).__name__)
            return JSONResponse({"ok": False}, headers={"Cache-Control": "no-store"})
        ms = round((asyncio.get_running_loop().time() - started) * 1000)
        log(
            "info",
            "voice_transcribe",
            status="ok" if text else "empty",
            ms=ms,
            audio_bytes=len(audio),
            mime=clean_mime,
            language=clip.language,
            model=google.model,
        )
        if not text:
            return JSONResponse(
                {"ok": False, "reason": "empty"}, headers={"Cache-Control": "no-store"}
            )
        return JSONResponse({"ok": True, "text": text}, headers={"Cache-Control": "no-store"})

    @app.get("/api/chat")
    async def snapshot(r: Request) -> Data:
        limits.check(r, 120)
        actor, session = await authorize(r)
        state, cursor = await run(repo.snapshot, actor)
        tools = Tools(settings.port, grants, actor, session, uuid4(), lambda _: None)
        try:
            cart = require(await tools.call("view_cart", {}))["cart"]
            latest = await run(recent_orders, store.engine, actor, 5)
            if latest:
                recent_ids = [o["order_id"] for o in latest]
                state["recent"] = recent_ids
                state["orders"] = {o["order_id"]: o for o in latest}
                state["order"] = latest[0]
            else:
                state.pop("recent", None)
                state.pop("orders", None)
            # Never combine a prior conversation revision with a new cart committed
            # by an in-flight turn in a different tab.
            current, _ = await run(repo.snapshot, actor)
            if current["revision"] != state["revision"]:
                raise Denied(409, "REFRESH_CHAT")
            return {
                **present(state, cart, settings.twiggy_clock_ist),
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
        activity: list[Data] = []

        def emit(event: Data | None) -> None:
            if event and event.get("type") == "tool" and event.get("status") != "pending":
                activity.append(
                    {
                        k: event[k]
                        for k in (
                            "type",
                            "turn_id",
                            "call_id",
                            "name",
                            "purpose",
                            "status",
                            "ms",
                            "count",
                        )
                        if k in event
                    }
                )
            queue.put_nowait(event)

        tools = Tools(settings.port, grants, actor, session, turn.turn_id, emit)

        async def save() -> None:
            await run(repo.save, actor, turn.turn_id, state, False)

        order_statuses = await run(repo.order_statuses, actor)
        # Reconcile only known receipts against committed owner events. Reserving
        # track_order for explicit tracking avoids duplicate calls in a single turn.
        for key, order in state.get("orders", {}).items():
            latest = order_statuses.get(key)
            if latest and latest != order["status"]:
                order["status"] = latest
                order.pop("updated_at", None)
                if latest in {"DELIVERED", "CANCELLED"}:
                    order["eta_minutes"] = 0 if latest == "DELIVERED" else None
                if state.get("order") and state["order"].get("order_id") == key:
                    state["order"] = order
        controller = Controller(tools, state, turn, save, google, order_statuses=order_statuses)
        if closed_menu(state, minute_ist(settings.twiggy_clock_ist)):
            state.update(options=[], pool=[], has_more=False)

        async def process() -> None:
            try:
                used_llm = False
                try:
                    async with asyncio.timeout(32):
                        if google is not None:
                            reply, used_llm = await run_agent(controller, google)
                        else:
                            state["reply_source"] = "local"
                            state.pop("fallback_reason", None)
                            reply = await controller.run()
                except Reply as denial:
                    reply = str(denial)
                except (Offline, TimeoutError):
                    state.update(card=None, revision=turn.revision + 1)
                    # A failed view_cart has no authoritative new cart version.
                    if controller.cart:
                        state["version"] = controller.cart["version"]
                    warning = "Order service unavailable. Check your basket before trying again."
                    record_reply(
                        state,
                        localize(warning) if SIGNAL.search(turn.text.lower()) else warning,
                        activity,
                    )
                    await run(repo.save, actor, turn.turn_id, state, True)
                    emit({"type": "error", "code": "MCP_UNAVAILABLE"})
                    return
                if not controller.cart:
                    state.update(card=None, revision=turn.revision + 1)
                    await run(repo.save, actor, turn.turn_id, state, True)
                    emit({"type": "error", "code": "PROFILE_REQUIRED"})
                    return
                # Use the current utterance. A past Hinglish request must not
                # force future English queries into the same language.
                state.pop("hinglish", None)
                if not used_llm and SIGNAL.search(turn.text.lower()):
                    reply = localize(reply)
                if "?" in reply:
                    state["question"] = reply
                state.update(version=controller.cart["version"], revision=turn.revision + 1)
                record_reply(state, reply, activity, turn.text.strip())
                await run(repo.save, actor, turn.turn_id, state, True)
                for index, word in enumerate(reply.split(" ")):
                    emit({"type": "text", "text": word if index == 0 else " " + word})
                    await asyncio.sleep(0.015)
                emit(
                    {
                        "type": "final",
                        "state": {
                            **present(state, controller.cart, settings.twiggy_clock_ist),
                            "search_mode": "google" if google else "local",
                        },
                    }
                )
            except (Exception, asyncio.CancelledError) as exc:
                # Never persist partially computed state or replay a write. A completed
                # or superseded turn cannot release another request's lease.
                with suppress(Exception):
                    await asyncio.shield(run(repo.release, actor, turn.turn_id))
                if isinstance(exc, asyncio.CancelledError):
                    raise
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
