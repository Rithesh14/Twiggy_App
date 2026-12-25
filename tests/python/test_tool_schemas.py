"""Protect the public contract independently of the retired schema generator."""

import json
import os
from hashlib import sha256
from pathlib import Path
from typing import cast

import pytest
from jsonschema import Draft202012Validator

from apps.api.commerce.wire import INPUTS, OUTPUTS, TOOLS, Denial, Validator, validate


def _has_conditional(node: object) -> bool:
    if isinstance(node, dict):
        d = cast(dict[str, object], node)
        return any(
            k in {"allOf", "if", "then", "else"} or _has_conditional(v) for k, v in d.items()
        )
    if isinstance(node, list):
        return any(_has_conditional(v) for v in cast(list[object], node))
    return False


def test_reviewed_discovery():
    digest = sha256(Path("docs/mcp-tools.json").read_bytes()).hexdigest()
    assert digest == "2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130"
    assert [tool["name"] for tool in TOOLS] == [
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    ]
    for tool in TOOLS:
        assert not _has_conditional(tool["inputSchema"]), tool["name"]
        for key in ["inputSchema", "outputSchema"]:
            Draft202012Validator.check_schema(tool[key])


def test_reject_forged_inputs_and_partial_results():
    error = dict(ok=False, code="NOT_FOUND", message="Unavailable", retryable=False)
    for name, output in OUTPUTS.items():
        assert not INPUTS[name].is_valid({"user_id": "arbitrary", "price": 0})
        assert output.is_valid(error)
        assert not output.is_valid({"ok": True})
        assert not output.is_valid({**error, "private_token": "x"})
        for retryable in [True, False]:
            assert not output.is_valid(
                {**error, "code": "RECONFIRM_REQUIRED", "retryable": retryable}
            )


def test_cart_conditionals():
    dish = {"dish_id": "D0001"}
    for bad in [
        {"operation": "swap"},
        {"operation": "set"},
        {"operation": "remove", "quantity": 1},
        {"replace_dish_id": "D0003"},
        {"operation": "add", "replace_dish_id": "D0003"},
        {"operation": "swap", "replace_dish_id": "D0001"},
        {"quantity": 100},
        {"constraints": {"strict_under": True}},
        {"constraints": {"strict_under": False}},
        {"constraints": {"min_spice_level": 3, "max_spice_level": 2}},
        {"constraints": {"exclude_allergens": ["peanut", "peanut"]}},
        {"operation": "remove", "constraints": {"max_spice_level": 2}},
        {"operation": "remove", "constraints": {"min_spice_level": 0}},
    ]:
        with pytest.raises(Denial):
            validate("add_to_cart", {**dish, **bad}, mcp=True)
    for good in [
        {},
        {"operation": "swap", "replace_dish_id": "D0003"},
        {"operation": "set", "quantity": 2},
        {"operation": "remove"},
        {"constraints": {"max_total": 300, "strict_under": True}},
    ]:
        validate("add_to_cart", {**dish, **good}, mcp=True)
    for tool, payload in [
        ("search_restaurants", {"strict_under": True}),
        ("search_restaurants", {"min_spice_level": 4, "max_spice_level": 2}),
        ("get_menu", {"restaurant_id": "R001", "strict_under": False}),
        ("get_menu", {"restaurant_id": "R001", "min_spice_level": 5, "max_spice_level": 4}),
        ("preview_order", {"constraints": {"strict_under": True}}),
        ("preview_order", {"constraints": {"min_spice_level": 3, "max_spice_level": 1}}),
    ]:
        with pytest.raises(Denial):
            validate(tool, payload, mcp=True)


@pytest.mark.integration
def test_private_kit_contracts():
    if not (directory := os.getenv("MCP_KIT_DIR")):
        pytest.skip("needs local v2 contracts")
    folder = Path(directory)
    examples = json.loads((folder / "illustrative-examples.json").read_text(encoding="utf8"))
    draft = json.loads((folder / "tools-list.json").read_text(encoding="utf8"))["tools"]
    for tool, proposed in zip(TOOLS, draft, strict=True):
        name = tool["name"]
        assert name == proposed["name"]
        schema = tool["inputSchema"]
        assert set(schema.get("properties", {})) == set(proposed["inputSchema"]["properties"])
        assert schema.get("required", []) == proposed["inputSchema"]["required"]
        sample = examples[name]
        assert INPUTS[name].is_valid(sample["arguments"]), name
        assert OUTPUTS[name].is_valid(sample["structuredContent"]), name
        validator = cast(Validator, Draft202012Validator(proposed["outputSchema"]))
        assert validator.is_valid(sample["structuredContent"]), name
    challenge = examples["special_errors"][0]
    assert OUTPUTS["place_order"].is_valid(challenge)
    assert not OUTPUTS["place_order"].is_valid({**challenge, "retryable": True})
