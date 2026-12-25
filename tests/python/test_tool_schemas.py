"""Protect the public contract independently of the retired schema generator."""

import json
import os
from hashlib import sha256
from pathlib import Path
from typing import cast

import pytest
from jsonschema import Draft202012Validator

from apps.api.commerce.wire import INPUTS, OUTPUTS, TOOLS, Validator


def test_reviewed_discovery():
    digest = sha256(Path("docs/mcp-tools.json").read_bytes()).hexdigest()
    assert digest == "f3e3fde8e5c1d39203606261599895187bb8578ac1f9e11d31dfcdcb7a8681fb"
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
    validate = INPUTS["add_to_cart"].is_valid
    dish = {"dish_id": "D0001"}
    for bad in [
        {"operation": "swap"},
        {"operation": "set"},
        {"operation": "remove", "quantity": 1},
        {"replace_dish_id": "D0003"},
        {"quantity": 100},
        {"constraints": {"strict_under": True}},
        {"constraints": {"min_spice_level": 3, "max_spice_level": 2}},
        {"constraints": {"exclude_allergens": ["peanut", "peanut"]}},
        {"operation": "remove", "constraints": {"max_spice_level": 2}},
    ]:
        assert not validate({**dish, **bad})
    for good in [
        {},
        {"operation": "swap", "replace_dish_id": "D0003"},
        {"operation": "set", "quantity": 2},
        {"operation": "remove"},
        {"constraints": {"max_total": 300, "strict_under": True}},
    ]:
        assert validate({**dish, **good})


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
