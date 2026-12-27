"""Use the pinned public tool schemas as a single contract for the two adapters."""

import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, cast

from jsonschema import Draft202012Validator

from ..contracts import Evaluation

type Data = dict[str, Any]
TOOLS: list[Data] = json.loads(
    (Path(__file__).resolve().parents[3] / "docs/mcp-tools.json").read_text(encoding="utf8")
)["tools"]


class Validator(Protocol):
    def is_valid(self, instance: Data, /) -> bool: ...


INPUTS: dict[str, Validator] = {t["name"]: Draft202012Validator(t["inputSchema"]) for t in TOOLS}
OUTPUTS: dict[str, Validator] = {t["name"]: Draft202012Validator(t["outputSchema"]) for t in TOOLS}
ORDER = {t["name"]: list(t["inputSchema"]["properties"]) for t in TOOLS}
RULE_FIELDS = list(
    next(t for t in TOOLS if t["name"] == "add_to_cart")["inputSchema"]["properties"][
        "constraints"
    ]["properties"]
)
INTEGERS = {
    "expected_version",
    "quantity",
    "limit",
    "max_eta_minutes",
    "min_spice_level",
    "max_spice_level",
}
MONEY = {"max_price", "max_total"}
NUMBERS = INTEGERS | MONEY | {"min_rating", "min_dish_rating"}
TEXT = {"query", "cuisine", "restaurant_name", "request_id", "order_id", "confirmation_id"}


class Denial(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class CityClosed(Denial):
    def __init__(self, opening: str | None):
        super().__init__("RESTAURANT_CLOSED")
        self.opening = opening


def query_fields(pairs: list[tuple[str, str]]) -> Data:
    q: Data = {}
    for name, v in pairs:
        if name == "exclude_allergens":
            q.setdefault(name, []).append(v)
        elif name in q:
            raise Denial("INVALID_REQUEST")
        elif name in NUMBERS:
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", v):
                raise Denial("INVALID_REQUEST")
            q[name] = Decimal(v)
        elif name in {"veg_only", "strict_under", "prefer_usual"} and v in {"true", "false"}:
            q[name] = v == "true"
        else:
            q[name] = v
    return q


def _normalize(raw: object, mcp: bool, nested: bool = False) -> Data:
    if not isinstance(raw, dict):
        raise ValueError
    result: Data = {}
    for k, v in cast(Data, raw).items():
        if k == "constraints":
            if nested:
                raise ValueError
            v = _normalize(v, mcp, True)
        elif k == "exclude_allergens":
            if not isinstance(v, list) or len(cast(list[object], v)) > 80:
                raise ValueError
            labels: list[str] = []
            for label in cast(list[object], v):
                if not isinstance(label, str):
                    raise ValueError
                labels.append(label.strip())
            if mcp and len(set(labels)) != len(labels):
                raise ValueError
            v = Evaluation.normalize(labels)
        elif k in MONEY:
            if type(v) is float:
                v = Decimal(str(v))
            v = float(Evaluation.money(v))
        elif k in NUMBERS and isinstance(v, (Decimal, float)):
            if isinstance(v, float):
                v = Decimal(str(v))
            if not v.is_finite() or not 0 <= v <= 9007199254740991:
                raise ValueError
            if k in INTEGERS and v != v.to_integral_value():
                raise ValueError
            v = int(v) if k in INTEGERS else float(v)
        elif isinstance(v, str):
            if k in TEXT:
                v = v.strip()
            if "\0" in v or (k not in TEXT and v != v.strip()):
                raise ValueError
            if len(v.encode("utf-16-le")) > 2 * (
                {"cuisine": 80, "restaurant_name": 120}.get(
                    k, 136 if k == "order_id" and v.startswith("request:") else 128
                )
            ):
                raise ValueError
        result[k] = v
    return result


def _check_rules(name: str, data: Data) -> None:
    # Enforce cross-field rules in code so tool inputSchemas stay flat for Claude Code/Anthropic.
    rules = data.get("constraints", {}) if name in {"add_to_cart", "preview_order"} else data
    if "strict_under" in rules and "max_total" not in rules:
        raise ValueError
    if (
        "min_spice_level" in rules
        and "max_spice_level" in rules
        and rules["min_spice_level"] > rules["max_spice_level"]
    ):
        raise ValueError
    if name == "add_to_cart":
        op = data.get("operation", "add")
        if op == "set" and "quantity" not in data:
            raise ValueError
        if (op == "swap") != ("replace_dish_id" in data):
            raise ValueError
        if op == "remove" and (
            "quantity" in data or "min_spice_level" in rules or "max_spice_level" in rules
        ):
            raise ValueError
        if data["dish_id"] == data.get("replace_dish_id"):
            raise ValueError


def validate(name: str, raw: object, *, mcp: bool = False) -> Data:
    try:
        data = _normalize(raw, mcp or name == "preview_order")
        if not INPUTS[name].is_valid(data):
            raise ValueError
        _check_rules(name, data)
        if name == "add_to_cart":
            data.setdefault("operation", "add")
        if "constraints" in data:
            c = data["constraints"]
            data["constraints"] = {k: c[k] for k in RULE_FIELDS if k in c}
        return {k: data[k] for k in ORDER[name] if k in data}
    except (ValueError, TypeError, OverflowError):
        raise Denial("INVALID_ARGUMENTS" if mcp else "INVALID_REQUEST") from None


def checked(name: str, data: Data) -> Data:
    if not OUTPUTS[name].is_valid(data):
        raise RuntimeError("Invalid commerce result")
    return data
