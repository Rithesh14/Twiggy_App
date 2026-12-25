import ast
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from apps.api.delegation import Delegations, Grant
from apps.api.genie.client import Data, Offline, Tools
from apps.api.genie.controller import Controller, Turn, handle


def test_controller_imports_only_the_gateway_and_language_layer():
    for path in Path("apps/api/genie").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(a.name for a in node.names)]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                continue
            for name in names:
                assert set(name.split(".")).isdisjoint(
                    {"service", "db", "commerce", "sqlalchemy", "psycopg", "rest", "IdentityStore"}
                ), path


def test_single_use_and_expiring_delegation():
    grants = Delegations()
    grant = Grant(uuid4(), uuid4(), "fake-session", "view_cart", {})
    token = grants.issue(grant)
    assert grants.resolve(token) is grant
    assert "fake-session" not in repr(grant)
    assert not grant.consume("place_order", {})
    assert not grant.consume("view_cart", {"cart_id": "foreign"})
    assert grant.consume("view_cart", {})
    assert not grant.consume("view_cart", {})
    grants.revoke(token)
    assert not grants.resolve(token)
    grant = Grant(uuid4(), uuid4(), "fake-session", "view_cart", {}, deadline=0)
    assert not grants.resolve(grants.issue(grant))
    assert not grant.consume("view_cart", {})
    assert handle("first", "one") != handle("second", "one")


def test_interrupted_approval_checks_receipt_instead_of_submitting_twice():
    card = uuid4()
    turn = Turn(turn_id=uuid4(), text="yes", revision=1, cart_version=1, card_id=card)
    state: Data = {"card": {"id": str(card)}, "version": 1}
    checkpoint: Data = {}
    tools = Mock(spec=Tools)
    tools.session = "local-test"
    tools.call = AsyncMock(
        side_effect=[
            {"ok": True, "cart": {"version": 1, "can_preview": True}},
            Offline(),
            {"ok": True, "cart": {"version": 2}},
            {"ok": True, "order": {"order_id": "receipt", "status": "PLACED"}},
        ]
    )

    async def save():
        checkpoint.update(state)

    with pytest.raises(Offline):
        asyncio.run(Controller(tools, state, turn, save, None).run())
    assert "card" not in checkpoint
    assert checkpoint["uncertain"] == "genie-" + str(turn.turn_id)
    retry = Turn(turn_id=uuid4(), text="yes", revision=2, cart_version=2, card_id=card)
    reply = asyncio.run(Controller(tools, checkpoint, retry, save, None).run())
    assert "receipt" in reply and "uncertain" not in checkpoint
    assert checkpoint["order"]["order_id"] == "receipt"
    assert [c.args[0] for c in tools.call.await_args_list] == [
        "view_cart",
        "place_order",
        "view_cart",
        "track_order",
    ]
    tools.call.assert_awaited_with(
        "track_order", {"order_id": "request:genie-" + str(turn.turn_id)}
    )
