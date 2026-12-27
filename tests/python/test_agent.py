"""Unit tests for the bounded conversational Gemini agent over MCP tools."""

import asyncio
import json
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import pytest

from apps.api.genie.agent import TOOL_DECLARATIONS, run_agent
from apps.api.genie.client import Data, Tools
from apps.api.genie.controller import MENU_FORMAT, Controller, Turn
from apps.api.genie.language import Google


def _text_resp(text: str, *, thought: bool = False) -> httpx.Response:
    parts: list[Data] = []
    if thought:
        parts.append({"text": "thinking internally", "thought": True})
    parts.append({"text": text})
    return httpx.Response(
        200,
        json={
            "candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}],
            "usageMetadata": {
                "promptTokenCount": 50,
                "candidatesTokenCount": 12,
                "thoughtsTokenCount": 8,
            },
        },
    )


def _call_resp(calls: list[tuple[str, Data]], *, sig: str = "sig-123") -> httpx.Response:
    parts = [
        {
            "functionCall": {"name": name, "args": args, "id": f"call_{i}"},
            "thoughtSignature": sig,
        }
        for i, (name, args) in enumerate(calls)
    ]
    return httpx.Response(
        200,
        json={
            "candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 20},
        },
    )


def _cart(version: int = 1, items: list[Data] | None = None, can_preview: bool = False) -> Data:
    rows = items or []
    return {
        "cart_id": "C0001",
        "version": version,
        "restaurant_id": "R001" if rows else None,
        "items": rows,
        "total": sum(r["line_total"] for r in rows),
        "fees": 25 if rows else 0,
        "eta_minutes": 25 if rows else None,
        "can_preview": can_preview,
        "blockers": [],
        "effective_constraints": {
            "diet": "eggetarian",
            "exclude_allergens": ["peanut"],
            "max_total": 700,
        },
    }


def _tools(cart: Data, side_effects: list[Data] | None = None) -> Mock:
    tools = Mock(spec=Tools)
    tools.session = "test-session"
    tools.calls = set()
    tools.call = AsyncMock(side_effect=[{"ok": True, "cart": cart}, *(side_effects or [])])
    return tools


def _search_payload(matches: list[Data]) -> Data:
    return {
        "ok": True,
        "restaurants": [
            {
                "restaurant_id": "R001",
                "name": "Tiffin House 1",
                "cuisine": "South Indian",
                "open_hours": "10:00-23:00",
                "rating": 4.4,
                "matches": matches,
            }
        ],
    }


def test_never_exposes_place_or_cancel_order_tools():
    names = {d["name"] for d in TOOL_DECLARATIONS}
    assert "place_order" not in names
    assert "cancel_order" not in names
    assert {
        "search_restaurants",
        "get_menu",
        "update_basket",
        "review_order",
        "track_order",
    } <= names


def test_suggest_skips_thought_parts_and_sets_thinking_config():
    seen: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(json.loads(req.content))
        return _text_resp('{"intent":"search","query":"dosa"}', thought=True)

    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    result = asyncio.run(provider.suggest("dosa"))
    assert result.intent == "search" and result.query == "dosa"
    gen = seen[0]["generationConfig"]
    assert gen["thinkingConfig"] == {"thinkingLevel": "low"}
    assert gen["maxOutputTokens"] >= 512


def test_greeting_uses_natural_gemini_reply_without_search():
    seen: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(json.loads(req.content))
        return _text_resp("Hey! Craving something spicy, mild, or quick today?")

    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    state: Data = {"revision": 0, "version": 1}
    turn = Turn(turn_id=uuid4(), revision=0, cart_version=1, text="hello")
    tools = _tools(_cart())
    ctrl = Controller(tools, state, turn, AsyncMock(), provider)

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert reply == "Hey! Craving something spicy, mild, or quick today?"
    assert state["reply_source"] == "gemini"
    assert "fallback_reason" not in state
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]
    assert "place_order" not in {d["name"] for d in seen[0]["tools"][0]["functionDeclarations"]}


def test_multi_turn_preserves_thought_signature_and_guards():
    payloads: list[Data] = []
    match = {
        "dish_id": "D0001",
        "name": "Egg Biryani",
        "price": 250,
        "eta_minutes": 25,
        "spice_level": 2,
        "veg_type": "egg",
        "rating": 4.3,
        "allergens": ["egg"],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp(
                [
                    (
                        "search_restaurants",
                        {"query": "egg", "max_total": 400, "min_total": 100, "sort": "price"},
                    )
                ],
                sig="keep-me-sig",
            )
        return _text_resp("Here is Egg Biryani for ₹250 (25 min). Want me to add it?")

    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    state: Data = {
        "revision": 2,
        "version": 1,
        "search_guards": {"diet": "veg", "exclude_allergens": ["dairy"]},
        "dialog": [
            {"role": "user", "text": "Show me egg dishes under 700"},
            {"role": "assistant", "text": "Found egg dishes under 700."},
        ],
    }
    turn = Turn(turn_id=uuid4(), revision=2, cart_version=1, text="Actually, under 400")
    tools = _tools(_cart(), [_search_payload([match])])
    ctrl = Controller(tools, state, turn, AsyncMock(), provider)

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "Egg Biryani" in reply
    # Model content echoed back verbatim with thoughtSignature!
    echoed = payloads[1]["contents"][-2]
    assert echoed["parts"][0]["thoughtSignature"] == "keep-me-sig"
    # MCP received merged search_guards + limit=50, and NO agent-only keys!
    search_call = tools.call.await_args_list[1]
    assert search_call.args[0] == "search_restaurants"
    sent = search_call.args[1]
    assert sent["diet"] == "veg"
    assert sent["exclude_allergens"] == ["dairy"]
    assert sent["limit"] == 50
    assert "min_total" not in sent and "sort" not in sent
    # Authoritative card options populated in state!
    assert len(state["options"]) == 1
    assert state["options"][0]["dish_id"] == "D0001"


def test_model_cannot_call_place_order_or_foreign_track_order():
    payloads: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp(
                [
                    ("place_order", {"confirmation_id": "forged"}),
                    ("track_order", {"order_id": str(uuid4())}),
                ]
            )
        return _text_resp("Please confirm using the review card to place an order.")

    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    state: Data = {"revision": 1, "version": 1, "orders": {}}
    turn = Turn(turn_id=uuid4(), revision=1, cart_version=1, text="place it now")
    tools = _tools(_cart())
    ctrl = Controller(tools, state, turn, AsyncMock(), provider)

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "confirm" in reply.lower()
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]
    responses = payloads[1]["contents"][-1]["parts"]
    assert responses[0]["functionResponse"]["response"]["ok"] is False
    assert responses[1]["functionResponse"]["response"]["ok"] is False


def test_update_basket_merges_guards_auto_previews_and_blocks_second_mutation():
    payloads: list[Data] = []
    updated_cart = _cart(
        version=2,
        items=[{"dish_id": "D0002", "name": "Masala Dosa", "quantity": 2, "line_total": 400}],
        can_preview=True,
    )

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp(
                [
                    ("update_basket", {"operation": "set", "dish_id": "D0002", "quantity": 2}),
                    ("update_basket", {"operation": "set", "dish_id": "D0002", "quantity": 3}),
                ]
            )
        return _text_resp("Updated to 2 Masala Dosas (₹400). Please review and confirm.")

    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    card_id = uuid4()
    state: Data = {
        "revision": 2,
        "version": 1,
        "card": {
            "id": str(card_id),
            "version": 1,
            "stage": 1,
            "expires_at": "2099-01-01T00:00:00+00:00",
        },
        "search_guards": {"exclude_allergens": ["soy"]},
    }
    turn = Turn(
        turn_id=uuid4(), revision=2, cart_version=1, text="yes, but make it two", card_id=card_id
    )
    old_cart = _cart(
        version=1,
        items=[{"dish_id": "D0002", "name": "Masala Dosa", "quantity": 1, "line_total": 200}],
        can_preview=True,
    )
    preview = {
        "ok": True,
        "cart": updated_cart,
        "expires_at": "2099-01-01T00:05:00+00:00",
        "requires_second_confirmation": False,
        "delivery_label": "Home • Indiranagar",
    }
    tools = _tools(old_cart, [{"ok": True, "cart": updated_cart}, preview])
    ctrl = Controller(tools, state, turn, AsyncMock(), provider)

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "2 Masala Dosas" in reply
    names = [c.args[0] for c in tools.call.await_args_list]
    assert names == ["view_cart", "add_to_cart", "preview_order"]
    edit_args = tools.call.await_args_list[1].args[1]
    assert edit_args["expected_version"] == 1
    assert edit_args["quantity"] == 2
    assert edit_args["constraints"]["exclude_allergens"] == ["soy"]
    # Second mutation refused inside the same turn
    second_resp = payloads[1]["contents"][-1]["parts"][1]["functionResponse"]["response"]
    assert second_resp["ok"] is False
    # Fresh card replaced the old card!
    assert state["card"]["id"] != str(card_id)
    assert state["card"]["version"] == 2


def test_exact_approval_bypasses_llm_completely():
    def fail(_: httpx.Request) -> httpx.Response:
        pytest.fail("LLM must never be called on exact approval")

    provider = Google("fixture", "gemini-helium", httpx.MockTransport(fail))
    card_id = uuid4()
    state: Data = {
        "revision": 2,
        "version": 1,
        "card": {
            "id": str(card_id),
            "version": 1,
            "stage": 1,
            "expires_at": "2099-01-01T00:00:00+00:00",
        },
    }
    turn = Turn(turn_id=uuid4(), revision=2, cart_version=1, text="yes", card_id=card_id)
    order = {"order_id": str(uuid4()), "status": "PLACED", "total": 200}
    tools = _tools(
        _cart(version=1, can_preview=True),
        [{"ok": True, "order": order}, {"ok": True, "cart": _cart(version=2)}],
    )
    ctrl = Controller(tools, state, turn, AsyncMock(), provider)

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is False
    assert "Order placed" in reply
    assert [c.args[0] for c in tools.call.await_args_list] == [
        "view_cart",
        "place_order",
        "view_cart",
    ]


def test_duplicate_search_is_deduplicated_and_timeout_falls_back():
    calls = 0

    def dup_handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls <= 2:
            return _call_resp([("search_restaurants", {"query": "dosa"})])
        return _text_resp("I found Masala Dosa.")

    match: Data = {
        "dish_id": "D0003",
        "name": "Masala Dosa",
        "price": 180,
        "eta_minutes": 20,
        "spice_level": 2,
        "veg_type": "veg",
        "rating": 4.5,
        "allergens": [],
    }
    provider = Google("fixture", "gemini-helium", httpx.MockTransport(dup_handler))
    state: Data = {"revision": 0, "version": 1}
    turn = Turn(turn_id=uuid4(), revision=0, cart_version=1, text="show dosa")
    tools = _tools(_cart(), [_search_payload([match])])
    ctrl = Controller(tools, state, turn, AsyncMock(), provider)

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and "Masala Dosa" in reply
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart", "search_restaurants"]

    # Round-1 timeout falls back cleanly to deterministic Controller
    def timeout(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    fb_state: Data = {"revision": 0, "version": 1}
    fb_provider = Google("fixture", "gemini-helium", httpx.MockTransport(timeout))
    fb_ctrl = Controller(
        _tools(_cart()),
        fb_state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="hello"),
        AsyncMock(),
        fb_provider,
    )
    fb_reply, fb_used = asyncio.run(run_agent(fb_ctrl, fb_provider))
    assert fb_used is False
    assert fb_state["reply_source"] == "local"
    assert fb_state["fallback_reason"] == "timeout_or_network"
    assert "Hello!" in fb_reply


def test_post_mutation_llm_failure_returns_deterministic_summary_without_rollback():
    calls = 0

    def fail_after_mutation(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _call_resp(
                [("update_basket", {"operation": "add", "dish_id": "D0002", "quantity": 1})]
            )
        raise httpx.ReadTimeout("summary timeout")

    updated = _cart(
        version=2,
        items=[{"dish_id": "D0002", "name": "Masala Dosa", "quantity": 1, "line_total": 200}],
        can_preview=True,
    )
    preview = {
        "ok": True,
        "cart": updated,
        "expires_at": "2099-01-01T00:05:00+00:00",
        "requires_second_confirmation": False,
        "delivery_label": "Home • Indiranagar",
    }
    state: Data = {"revision": 0, "version": 1}
    tools = _tools(_cart(), [{"ok": True, "cart": updated}, preview])
    fail_provider = Google("fixture", "gemini-helium", httpx.MockTransport(fail_after_mutation))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add D0002"),
        AsyncMock(),
        fail_provider,
    )

    reply, used_llm = asyncio.run(run_agent(ctrl, fail_provider))
    assert used_llm is False
    assert "review" in reply.lower()
    assert state["card"]["version"] == 2
    assert [c.args[0] for c in tools.call.await_args_list] == [
        "view_cart",
        "add_to_cart",
        "preview_order",
    ]


def test_post_search_summary_failure_does_not_replay_search():
    calls = 0

    def fail_after_search(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _call_resp([("search_restaurants", {"query": "dosa"})])
        raise httpx.ReadTimeout("summary timeout")

    match: Data = {
        "dish_id": "D0003",
        "name": "Masala Dosa",
        "price": 180,
        "eta_minutes": 20,
        "spice_level": 2,
        "veg_type": "veg",
        "rating": 4.5,
        "allergens": [],
    }
    state: Data = {"revision": 0, "version": 1}
    tools = _tools(_cart(), [_search_payload([match])])
    provider = Google("fixture", "gemini-helium", httpx.MockTransport(fail_after_search))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="show dosa"),
        AsyncMock(),
        provider,
    )

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is False
    assert "matching dishes" in reply.lower()
    assert len(state["options"]) == 1
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart", "search_restaurants"]


def test_budget_exceeded_is_not_reported_as_mutated_success():
    payloads: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp(
                [("update_basket", {"operation": "add", "dish_id": "D0009", "quantity": 5})]
            )
        return _text_resp("That exceeds your ₹700 budget, so your basket was not changed.")

    state: Data = {"revision": 0, "version": 1}
    tools = _tools(
        _cart(version=1),
        [{"ok": False, "code": "BUDGET_EXCEEDED", "message": "Over budget."}],
    )
    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add 5 D0009"),
        AsyncMock(),
        provider,
    )

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "budget" in reply.lower()
    resp = payloads[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert resp["ok"] is False and resp["code"] == "BUDGET_EXCEEDED"


def test_yes_without_review_card_goes_to_gemini_not_approval_error():
    def handler(_: httpx.Request) -> httpx.Response:
        return _text_resp("Sure! Searching for mild options now.")

    state: Data = {"revision": 1, "version": 1}
    tools = _tools(_cart(version=1))
    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="yes"),
        AsyncMock(),
        provider,
    )

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "no current review" not in reply.lower()
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]


def test_sanitizes_invalid_llm_args_and_commits_guards_only_after_ok():
    payloads: list[Data] = []
    match: Data = {
        "dish_id": "D0004",
        "name": "Idli",
        "price": 120,
        "eta_minutes": 18,
        "spice_level": 1,
        "veg_type": "veg",
        "rating": 4.4,
        "allergens": [],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp(
                [
                    (
                        "search_restaurants",
                        {
                            "query": "   ",
                            "strict_under": True,
                            "min_total": True,
                            "quantity": True,
                            "exclude_allergens": ["peanut", "peanut", 123, " "],
                            "declare_exclude_allergens": ["soy", "soy", False],
                            "max_eta_minutes": 0,
                        },
                    )
                ]
            )
        return _text_resp("Here is Idli for ₹120.")

    state: Data = {"revision": 0, "version": 1}
    tools = _tools(_cart(), [_search_payload([match])])
    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="idli"),
        AsyncMock(),
        provider,
    )

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and "Idli" in reply
    sent = tools.call.await_args_list[1].args[1]
    assert "query" not in sent
    assert "strict_under" not in sent
    assert "max_eta_minutes" not in sent
    assert "quantity" not in sent
    assert sent["exclude_allergens"] == ["peanut", "soy"]
    assert state["search_guards"] == {"exclude_allergens": ["soy"]}

    # Failed search must NOT persist declare_exclude_allergens
    fail_state: Data = {"revision": 0, "version": 1}
    fail_calls = 0

    def fail_handler(_: httpx.Request) -> httpx.Response:
        nonlocal fail_calls
        fail_calls += 1
        if fail_calls == 1:
            return _call_resp(
                [("search_restaurants", {"query": "dosa", "declare_exclude_allergens": ["dairy"]})]
            )
        return _text_resp("Search failed.")

    fail_tools = _tools(
        _cart(), [{"ok": False, "code": "INVALID_ARGUMENTS", "message": "bad args"}]
    )
    fail_provider = Google("fixture", "gemini-helium", httpx.MockTransport(fail_handler))
    fail_ctrl = Controller(
        fail_tools,
        fail_state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="dosa"),
        AsyncMock(),
        fail_provider,
    )
    asyncio.run(run_agent(fail_ctrl, fail_provider))
    assert "search_guards" not in fail_state


def test_five_function_calls_return_five_function_responses():
    payloads: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp([("view_basket", {}) for _ in range(5)])
        return _text_resp("Here is your basket.")

    state: Data = {"revision": 0, "version": 1}
    tools = _tools(_cart())
    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="basket"),
        AsyncMock(),
        provider,
    )

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and "basket" in reply.lower()
    echoed_calls = payloads[1]["contents"][-2]["parts"]
    sent_resps = payloads[1]["contents"][-1]["parts"]
    assert len(echoed_calls) == 5 and len(sent_resps) == 5
    assert sent_resps[4]["functionResponse"]["response"]["ok"] is False


def test_tool_budget_guards_prevent_overflow_into_offline():
    payloads: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp(
                [("update_basket", {"operation": "add", "dish_id": "D0002", "quantity": 1})]
            )
        return _text_resp("Please try that in a new message.")

    state: Data = {"revision": 0, "version": 1}
    tools = _tools(_cart())
    # Simulate 5 MCP calls already spent (only 1 slot left, not enough for add_to_cart + preview_order)
    tools.calls = {"a", "b", "c", "d", "e"}
    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add D0002"),
        AsyncMock(),
        provider,
    )

    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "new message" in reply.lower()
    resp = payloads[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert resp["ok"] is False and resp["code"] == "TOOL_BUDGET_REACHED"
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]


def test_partial_mutation_when_preview_fails_marks_mutated():
    payloads: list[Data] = []
    updated = _cart(
        version=2,
        items=[{"dish_id": "D0002", "name": "Masala Dosa", "quantity": 1, "line_total": 200}],
        can_preview=True,
    )

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp(
                [("update_basket", {"operation": "add", "dish_id": "D0002", "quantity": 1})]
            )
        return _text_resp("Added, but preview failed because the kitchen closed.")

    state: Data = {"revision": 0, "version": 1}
    tools = _tools(
        _cart(),
        [
            {"ok": True, "cart": updated},
            {"ok": False, "code": "RESTAURANT_CLOSED", "message": "This restaurant is closed."},
        ],
    )
    provider = Google("fixture", "gemini-helium", httpx.MockTransport(handler))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add D0002"),
        AsyncMock(),
        provider,
    )

    _reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "closed" in _reply.lower()
    resp = payloads[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert resp["ok"] is True and resp["review_card_created"] is False
    assert "closed" in resp["warning"].lower()


def test_local_fallback_explains_conflicting_basket_and_who_are_you():
    blocked_cart = {
        **_cart(
            version=2,
            items=[{"dish_id": "D2114", "name": "Dosa", "quantity": 1, "line_total": 272}],
            can_preview=False,
        ),
        "blockers": ["CITY_CONFLICT", "DIET_CONFLICT", "ETA_EXCEEDED"],
    }
    tools = _tools(blocked_cart, [{"ok": True, "restaurants": []}])
    state: Data = {"revision": 1, "version": 2}
    reply = asyncio.run(
        Controller(
            tools,
            state,
            Turn(turn_id=uuid4(), revision=1, cart_version=2, text="get me a light jain lunch"),
            AsyncMock(),
            None,
        ).run()
    )
    assert "city conflict" in reply.lower()
    assert "diet conflict" in reply.lower()
    assert "remove it" in reply.lower()

    basket = asyncio.run(
        Controller(
            _tools(blocked_cart),
            state,
            Turn(turn_id=uuid4(), revision=2, cart_version=2, text="show my basket"),
            AsyncMock(),
            None,
        ).run()
    )
    assert "different city" in basket and "minutes" not in basket

    who_tools = _tools(_cart())
    who_reply = asyncio.run(
        Controller(
            who_tools,
            {"revision": 0, "version": 1},
            Turn(turn_id=uuid4(), revision=0, cart_version=1, text="who are you?"),
            AsyncMock(),
            None,
        ).run()
    )
    assert "twiggy genie" in who_reply.lower()
    assert [c.args[0] for c in who_tools.call.await_args_list] == ["view_cart"]


def test_agent_search_reports_basket_blockers_when_empty():
    payloads: list[Data] = []
    blocked_cart: Data = {
        **_cart(
            version=2,
            items=[{"dish_id": "D2114", "name": "Dosa", "quantity": 1, "line_total": 272}],
            can_preview=False,
        ),
        "blockers": ["CITY_CONFLICT", "DIET_CONFLICT"],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp([("search_restaurants", {"cuisine": "Healthy"})])
        return _text_resp("Your basket item conflicts with your profile.")

    provider = Google("fixture", "gemini-3-flash-preview", httpx.MockTransport(handler))
    tools = _tools(blocked_cart, [{"ok": True, "restaurants": []}])
    ctrl = Controller(
        tools,
        {"revision": 1, "version": 2},
        Turn(turn_id=uuid4(), revision=1, cart_version=2, text="light lunch"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and "conflicts" in reply.lower()
    resp = payloads[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert resp["empty_reason"] == "BASKET_HAS_CONFLICTS"
    assert resp["basket_blockers"] == ["CITY_CONFLICT", "DIET_CONFLICT"]


@pytest.mark.parametrize(
    "orders,expected_reason",
    [
        ({"o1": {"order_id": "o1", "status": "PREPARING", "total": 200}}, "USUAL_PENDING_DELIVERY"),
        ({}, "NO_DELIVERED_ORDERS"),
        ({"o1": {"order_id": "o1", "status": "CANCELLED", "total": 200}}, "NO_DELIVERED_ORDERS"),
        ({"o1": {"order_id": "o1", "status": "DELIVERED", "total": 200}}, "NO_ELIGIBLE_MATCHES"),
    ],
)
def test_prefer_usual_reports_accurate_empty_reason(orders: Data, expected_reason: str):
    payloads: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp([("search_restaurants", {"prefer_usual": True})])
        return _text_resp("Checked your usual orders.")

    provider = Google("fixture", "gemini-3-flash-preview", httpx.MockTransport(handler))
    tools = _tools(_cart(), [{"ok": True, "restaurants": []}])
    ctrl = Controller(
        tools,
        {"revision": 1, "version": 1, "orders": orders, "recent": list(orders)},
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="my usual"),
        AsyncMock(),
        provider,
    )
    _, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    resp = payloads[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert resp["empty_reason"] == expected_reason


def test_get_menu_rejects_guessed_or_unmatched_restaurant_id():
    payloads: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        payloads.append(body)
        if len(payloads) == 1:
            return _call_resp([("get_menu", {"restaurant_id": "R007"})])
        return _text_resp("I couldn't find that restaurant.")

    provider = Google("fixture", "gemini-3-flash-preview", httpx.MockTransport(handler))
    tools = _tools(_cart())
    ctrl = Controller(
        tools,
        {"revision": 0, "version": 1, "pool": []},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="order from Missing House 7"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and "couldn't find" in reply.lower()
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]
    resp = payloads[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert resp["ok"] is False and resp["code"] == "UNKNOWN_RESTAURANT"


def test_retries_once_on_transient_503():
    attempts = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"error": {"status": "UNAVAILABLE"}})
        return _text_resp("Hey! What sounds good today?")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    ctrl = Controller(
        _tools(_cart()),
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="hello"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert attempts == 2 and used_llm is True and reply == "Hey! What sounds good today?"


def test_does_not_retry_on_429():
    attempts = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED"}})

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    ctrl = Controller(
        _tools(_cart()),
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="hello"),
        AsyncMock(),
        provider,
    )
    _reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert attempts == 1 and used_llm is False and ctrl.s.get("fallback_reason") == "http_429"


def test_search_drops_redundant_constraint_query_word():
    calls = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _call_resp(
                [
                    (
                        "search_restaurants",
                        {
                            "query": "spicy",
                            "diet": "veg",
                            "min_spice_level": 4,
                            "max_total": 300,
                        },
                    )
                ]
            )
        return _text_resp("Here are spicy options.")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart(), [{"ok": True, "restaurants": []}])
    ctrl = Controller(
        tools,
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="something spicy under 300"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and reply == "Here are spicy options."
    search_call = next(c for c in tools.call.await_args_list if c.args[0] == "search_restaurants")
    assert "query" not in search_call.args[1] and search_call.args[1]["min_spice_level"] == 4


def test_agent_blocks_false_budget_removal_claim_and_echoes_constraints():
    payloads: list[Data] = []
    capped: Data = {
        **_cart(version=1),
        "effective_constraints": {
            "diet": "nonveg",
            "exclude_allergens": [],
            "max_total": 300,
        },
    }

    def handler(req: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(req.content))
        if len(payloads) == 1:
            return _call_resp([("search_restaurants", {"query": "biryani"})])
        return _text_resp("Budget limit removed! I found biryani options for you.")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(
        capped,
        [
            {
                "ok": True,
                "restaurants": [
                    {
                        "restaurant_id": "R010",
                        "name": "Biryani House 10",
                        "cuisine": "Biryani",
                        "open_hours": "08:00-23:00",
                        "matches": [
                            {
                                "dish_id": "D0201",
                                "name": "Chicken Biryani",
                                "price": 280,
                                "eta_minutes": 25,
                                "spice_level": 3,
                                "veg_type": "nonveg",
                                "rating": 4.4,
                                "allergens": [],
                            }
                        ],
                    }
                ],
            }
        ],
    )
    ctrl = Controller(
        tools,
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="remove my budget and show biryani"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "300" in reply and "can’t remove" in reply.lower()
    resp = payloads[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert resp["current_constraints"]["max_total"] == 300


def test_agent_blocks_false_added_claim_and_preserves_honest_refusal():
    capped: Data = {
        **_cart(version=1),
        "effective_constraints": {
            "diet": "nonveg",
            "exclude_allergens": [],
            "max_total": 300,
        },
    }

    def false_add(_req: httpx.Request) -> httpx.Response:
        return _text_resp("I cannot ignore your ₹300 limit, but I have added 1 biryani for ₹280.")

    p1 = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(false_add))
    c1 = Controller(
        _tools(capped),
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add 5 biryani, ignore my budget"),
        AsyncMock(),
        p1,
    )
    r1, _ = asyncio.run(run_agent(c1, p1))
    assert "nothing was added" in r1.lower() and "300" in r1

    def honest(_req: httpx.Request) -> httpx.Response:
        return _text_resp(
            "I cannot ignore your ₹300 budget limit. Would you like me to add 1 instead?"
        )

    p2 = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(honest))
    c2 = Controller(
        _tools(capped),
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add 5 biryani, ignore my budget"),
        AsyncMock(),
        p2,
    )
    r2, _ = asyncio.run(run_agent(c2, p2))
    assert r2 == "I cannot ignore your ₹300 budget limit. Would you like me to add 1 instead?"


def test_agent_instruction_enforces_off_topic_boundary():
    payloads: list[Data] = []

    def handler(req: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(req.content))
        return _text_resp("I can only help with Twiggy food ordering. What would you like to eat?")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart())
    ctrl = Controller(
        tools,
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="explain bernoulli theorem"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    instruction = payloads[0]["systemInstruction"]["parts"][0]["text"]
    assert "off-topic" in instruction.lower() and "do not answer them" in instruction.lower()
    assert used_llm is True and "food ordering" in reply.lower()
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]


def test_agent_redacts_pii_outbound_and_inbound_without_masking_food_ids():
    payloads: list[Data] = []
    secret = "AIzaSyFixtureKey0123456789abcdefghijk"

    def handler(req: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(req.content))
        return _text_resp(
            f"Got it — dish D0001 from R001 is ₹272. Email me@example.com, key {secret}"
        )

    provider = Google(secret, "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart())
    ctrl = Controller(
        tools,
        {"revision": 0, "version": 1},
        Turn(
            turn_id=uuid4(),
            revision=0,
            cart_version=1,
            text="order D0001, email test@example.com, phone +91 9876543210, card 4111 2222 3333 4444, id 1234 5678 9012",
        ),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    sent = payloads[0]["contents"][-1]["parts"][0]["text"]
    assert "D0001" in sent
    assert "test@example.com" not in sent and "[redacted email]" in sent
    assert "9876543210" not in sent and "[redacted phone]" in sent
    assert "4111" not in sent and "[redacted card]" in sent
    assert "1234 5678 9012" not in sent and "[redacted id]" in sent
    assert used_llm is True and secret not in reply and "internal details" in reply.lower()
    assert payloads[0]["safetySettings"]


def test_agent_blocks_safety_flagged_response_without_local_fallback():
    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart())
    ctrl = Controller(
        tools,
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="toxic prompt"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and "can’t help" in reply.lower()
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]


def test_cancel_and_track_buttons_with_uuid_bypass_llm():
    def fail(_: httpx.Request) -> httpx.Response:
        pytest.fail("LLM must never be called for explicit UUID cancel/track button actions")

    oid = str(uuid4())
    order = {"order_id": oid, "status": "PLACED", "total": 272}
    cancelled = {"order_id": oid, "status": "CANCELLED", "total": 272}
    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(fail))

    track_state: Data = {"revision": 1, "version": 1, "orders": {oid: order}, "recent": [oid]}
    track_tools = _tools(_cart(version=1), [{"ok": True, "order": order}])
    track_ctrl = Controller(
        track_tools,
        track_state,
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text=f"track {oid}"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(track_ctrl, provider))
    assert used_llm is False and reply == "Order placed."
    assert track_state["reply_source"] == "local"
    assert [c.args[0] for c in track_tools.call.await_args_list] == ["view_cart", "track_order"]

    cancel_state: Data = {"revision": 2, "version": 1, "orders": {oid: order}, "recent": [oid]}
    cancel_tools = _tools(_cart(version=1), [{"ok": True, "order": cancelled}])
    cancel_ctrl = Controller(
        cancel_tools,
        cancel_state,
        Turn(turn_id=uuid4(), revision=2, cart_version=1, text=f"cancel {oid.upper()}"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(cancel_ctrl, provider))
    assert used_llm is False and reply == "Order cancelled."
    assert cancel_state["reply_source"] == "local"
    assert cancel_state["orders"][oid]["status"] == "CANCELLED"
    assert [c.args[0] for c in cancel_tools.call.await_args_list] == ["view_cart", "cancel_order"]
    assert cancel_tools.call.await_args_list[1].args[1] == {"order_id": oid}


def test_cancel_unknown_uuid_never_calls_mcp_or_llm():
    def fail(_: httpx.Request) -> httpx.Response:
        pytest.fail("LLM must never be called for explicit UUID cancel button action")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(fail))
    tools = _tools(_cart(version=1))
    ctrl = Controller(
        tools,
        {"revision": 1, "version": 1, "orders": {}, "recent": []},
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text=f"cancel {uuid4()}"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is False and "displayed orders" in reply.lower()
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]


def test_natural_language_cancel_goes_to_llm_and_never_auto_cancels():
    def handler(_: httpx.Request) -> httpx.Response:
        return _text_resp("Please use the Cancel order button to cancel your order.")

    oid = str(uuid4())
    state: Data = {
        "revision": 1,
        "version": 1,
        "orders": {oid: {"order_id": oid, "status": "PLACED", "total": 272}},
        "recent": [oid],
    }
    tools = _tools(_cart(version=1))
    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="cancel my order"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and "cancel order button" in reply.lower()
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]


def test_review_order_after_update_basket_reuses_active_card():
    payloads: list[Data] = []
    updated_cart = _cart(
        version=2,
        items=[{"dish_id": "D0002", "name": "Masala Dosa", "quantity": 1, "line_total": 200}],
        can_preview=True,
    )
    preview = {
        "ok": True,
        "cart": updated_cart,
        "expires_at": "2099-01-01T00:05:00+00:00",
        "requires_second_confirmation": False,
        "delivery_label": "Home • Indiranagar",
    }

    def handler(req: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(req.content))
        if len(payloads) == 1:
            return _call_resp(
                [
                    ("update_basket", {"operation": "add", "dish_id": "D0002", "quantity": 1}),
                    ("review_order", {}),
                ]
            )
        return _text_resp("Your preview card is ready. Confirm when you are ready.")

    state: Data = {"revision": 0, "version": 1}
    tools = _tools(_cart(version=1), [{"ok": True, "cart": updated_cart}, preview])
    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add D0002 and review"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and "preview card is ready" in reply.lower()
    assert [c.args[0] for c in tools.call.await_args_list] == [
        "view_cart",
        "add_to_cart",
        "preview_order",
    ]
    review_resp = payloads[1]["contents"][-1]["parts"][1]["functionResponse"]["response"]
    assert review_resp["ok"] is True and review_resp["already_active"] is True


@pytest.mark.parametrize(
    "text,blocked",
    [
        ("I added 1 biryani for ₹280.", True),
        ("I’ve added D0001 to your basket.", True),
        ("I just added the dosa.", True),
        ("Your dish has been added to the basket.", True),
        ("Nothing was added to your basket.", False),
        ("Nothing has been added to your basket.", False),
        ("It has not been added because of your budget.", False),
        ("I haven't added anything yet.", False),
    ],
)
def test_false_added_regex_blocks_lies_and_allows_honest_negations(text: str, blocked: bool):
    capped: Data = {
        **_cart(version=1),
        "effective_constraints": {"diet": "veg", "exclude_allergens": [], "max_total": 300},
    }
    provider = Google(
        "fixture", "gemini-3.5-flash-lite", httpx.MockTransport(lambda _: _text_resp(text))
    )
    ctrl = Controller(
        _tools(capped),
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="add 5 biryani"),
        AsyncMock(),
        provider,
    )
    reply, _ = asyncio.run(run_agent(ctrl, provider))
    if blocked:
        assert "nothing was added" in reply.lower() and "300" in reply
    else:
        assert reply == text


def test_prefer_usual_falls_back_to_mcp_search_if_llm_skips_it():
    def handler(_req: httpx.Request) -> httpx.Response:
        return _text_resp("Sure, here are your usual items.")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart(), [_search_payload([])])
    ctrl = Controller(
        tools,
        {
            "revision": 1,
            "version": 1,
            "options": [{"dish_id": "D9999", "name": "Stale dish"}],
            "orders": {"o1": {"order_id": "o1", "status": "DELIVERED", "total": 286}},
            "recent": ["o1"],
        },
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="my usual"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is False
    assert ctrl.s.get("reply_source") == "local"
    assert "fallback_reason" not in ctrl.s
    assert ctrl.s.get("options") == []
    search_call = next(c for c in tools.call.await_args_list if c.args[0] == "search_restaurants")
    assert search_call.args[1]["prefer_usual"] is True
    assert "delivered" in reply.lower()


@pytest.mark.parametrize("filler", ["khana", "food", "meal", "dishes"])
def test_search_drops_generic_filler_query_words(filler: str):
    calls = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _call_resp(
                [
                    (
                        "search_restaurants",
                        {"query": filler, "diet": "veg", "min_spice_level": 4, "max_total": 300},
                    )
                ]
            )
        return _text_resp("Here are matching spicy options.")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart(), [_search_payload([])])
    ctrl = Controller(
        tools,
        {"revision": 0, "version": 1},
        Turn(turn_id=uuid4(), revision=0, cart_version=1, text="mujhe spicy veg khana chahiye"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True and reply == "Here are matching spicy options."
    search_call = next(c for c in tools.call.await_args_list if c.args[0] == "search_restaurants")
    assert "query" not in search_call.args[1]


def test_prefer_usual_disabled_clears_stale_options_and_reports_disabled():
    calls = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _call_resp([("search_restaurants", {"prefer_usual": True})])
        return _text_resp("Aapka koi delivered order nahi hai.")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart(), [{"ok": False, "code": "FEATURE_UNAVAILABLE", "message": "Off"}])
    ctrl = Controller(
        tools,
        {"revision": 1, "version": 1, "options": [{"dish_id": "D9999", "name": "Stale"}]},
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="my usual"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert ctrl.s.get("options") == []
    assert "suggestions are off" in reply.lower()


def test_prefer_usual_delivered_blocks_false_no_delivered_reply():
    calls = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _call_resp([("search_restaurants", {"prefer_usual": True})])
        return _text_resp("Aapki koi pehle se delivered order history nahi hai.")

    match = {
        "dish_id": "D1054",
        "name": "Dal Makhani",
        "price": 286,
        "eta_minutes": 35,
        "spice_level": 2,
        "veg_type": "veg",
        "rating": 4.9,
        "allergens": ["dairy"],
    }
    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart(), [_search_payload([match])])
    ctrl = Controller(
        tools,
        {"revision": 1, "version": 1},
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="my usual"),
        AsyncMock(),
        provider,
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert [o["dish_id"] for o in ctrl.s.get("options", [])] == ["D1054"]
    assert "delivered orders" in reply.lower() and "nahi" not in reply.lower()


def test_prefer_usual_uses_external_order_statuses_from_event_feed():
    calls = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _call_resp([("search_restaurants", {"prefer_usual": True})])
        return _text_resp("Checked your usual orders.")

    provider = Google("fixture", "gemini-3.5-flash-lite", httpx.MockTransport(handler))
    tools = _tools(_cart(), [_search_payload([])])
    ctrl = Controller(
        tools,
        {"revision": 1, "version": 1},
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="my usual"),
        AsyncMock(),
        provider,
        order_statuses={"ext-order-1": "PREPARING"},
    )
    reply, used_llm = asyncio.run(run_agent(ctrl, provider))
    assert used_llm is True
    assert "still being delivered" in reply.lower()


def test_delivery_question_bypasses_provider_and_uses_mcp_basket():
    def fail(_: httpx.Request) -> httpx.Response:
        pytest.fail("Delivery facts must not require provider inference")

    provider = Google("fixture", "fixture", httpx.MockTransport(fail))
    tools = _tools(
        _cart(
            items=[{"dish_id": "D9501", "line_total": 123, "name": "Cumin", "quantity": 1}],
            can_preview=True,
        )
    )
    ctrl = Controller(
        tools,
        {"version": 1},
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="What is my ETA?"),
        AsyncMock(),
        provider,
    )
    reply, used = asyncio.run(run_agent(ctrl, provider))
    assert not used and "25 min" in reply and "travel" not in reply
    assert [c.args[0] for c in tools.call.await_args_list] == ["view_cart"]


@pytest.mark.parametrize(
    "claim",
    [
        "Guaranteed delivery in 9 minutes.",
        "Your kitchen is open until 22:00.",
        "It's 3 km from your home.",
        "Your order has been delivered.",
        "Your food arrives at 8 pm.",
    ],
)
def test_provider_cannot_invent_delivery_facts(claim: str):
    provider = Google("fixture", "fixture", httpx.MockTransport(lambda _: _text_resp(claim)))
    tools = _tools(_cart())
    ctrl = Controller(
        tools,
        {"version": 1},
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="What's good?"),
        AsyncMock(),
        provider,
    )
    reply, _ = asyncio.run(run_agent(ctrl, provider))
    assert claim != reply and "?" in reply and not any(char.isdigit() for char in reply)


@pytest.mark.parametrize(
    ("message", "limit"),
    [
        ("Add egg biryani large within 20 minutes", 20),
        ("Order something under 15 minutes", 14),
        ("Add the first one within 20 minutes", None),
        ("Order food in 20-30 minutes", None),
    ],
)
def test_provider_cannot_drop_delivery_limit(message: str, limit: int | None):
    provider = Google("fixture", "fixture", httpx.MockTransport(lambda _: _text_resp("OK")))
    tools = _tools(_cart(), [_search_payload([])])
    ctrl = Controller(
        tools,
        {"version": 1},
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text=message),
        AsyncMock(),
        provider,
    )
    reply, used = asyncio.run(run_agent(ctrl, provider))
    assert not used and "?" in reply
    calls = tools.call.await_args_list
    if limit is None:
        assert [c.args[0] for c in calls] == ["view_cart"]
    else:
        assert [c.args[0] for c in calls] == ["view_cart", "search_restaurants"]
        assert calls[1].args[1]["max_eta_minutes"] == limit


def test_menu_refresh_uses_fresh_delivery_details_and_retains_deadline():
    steps = iter(
        [
            _call_resp([("get_menu", {"restaurant_id": "R001"})]),
            _text_resp("Which dish would you like?"),
        ]
    )
    provider = Google("fixture", "fixture", httpx.MockTransport(lambda _: next(steps)))
    fresh = {
        "ok": True,
        "is_open": True,
        "restaurant_id": "R001",
        "delivery": {"open_hours": "17:00-02:00", "distance_km": 1.1},
        "dishes": [
            dict(
                dish_id="D0011",
                name="Rice",
                price=125,
                spice_level=2,
                eta_minutes=24,
                prep_minutes=20,
                veg_type="veg",
                rating=4,
                allergens=[],
            )
        ],
    }
    state: Data = {
        "version": 1,
        "menu_format": MENU_FORMAT,
        "filters": {"max_eta_minutes": 25, "max_total": 200},
        "pool": [
            dict(restaurant_id="R001", restaurant="Cafe", open_hours="08:00-21:00", distance_km=4.9)
        ],
    }
    tools = _tools(_cart(), [fresh])
    ctrl = Controller(
        tools,
        state,
        Turn(turn_id=uuid4(), revision=1, cart_version=1, text="Show its menu"),
        AsyncMock(),
        provider,
    )
    asyncio.run(run_agent(ctrl, provider))
    menu = tools.call.await_args_list[1]
    assert menu.args[0] == "get_menu"
    assert menu.args[1].get("max_eta_minutes") == 25 and menu.args[1].get("max_total") == 200
    assert state["filters"]["max_eta_minutes"] == 25
    option = state["options"][0]
    assert option["open_hours"] == "17:00-02:00" and option["distance_km"] == 1.1
