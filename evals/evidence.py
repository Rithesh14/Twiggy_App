"""Ephemeral comparison of received arguments. No cases, labels or service imports."""

import json
from hashlib import sha256
from typing import Any


def digest(value: object) -> str:
    if isinstance(value, str):
        value = value.casefold()
    elif isinstance(value, float) and value.is_integer():
        value = int(value)
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def search_proof(arguments: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in arguments.items():
        if key == "exclude_allergens" and type(value) is list:
            # Compare a set of exclusions with the union of the requested and saved ones.
            result[key] = ",".join(sorted(digest(tag) for tag in arguments[key]))
        else:
            result[key] = digest(value)
    return result
