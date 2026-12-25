"""One-use, short-lived grants held by the local HTTP gateway only."""

from dataclasses import dataclass, field
from secrets import token_urlsafe
from time import monotonic
from typing import Any
from uuid import UUID


@dataclass
class Grant:
    actor: UUID
    turn: UUID
    session: str = field(repr=False)
    tool: str
    arguments: dict[str, Any] = field(repr=False)
    replacement: tuple[str, str] | None = None
    challenge: str | None = field(default=None, repr=False)
    deadline: float = field(default_factory=lambda: monotonic() + 10)
    used: bool = False

    def consume(self, name: str, arguments: dict[str, Any]) -> bool:
        if (
            self.used
            or monotonic() >= self.deadline
            or self.tool != name
            or self.arguments != arguments
        ):
            return False
        self.used = True
        return True


class Delegations:
    def __init__(self):
        self.active: dict[str, Grant] = {}

    def issue(self, grant: Grant) -> str:
        now = monotonic()
        for expired in [token for token, old in self.active.items() if old.deadline <= now]:
            self.revoke(expired)
        key = "Bearer genie_" + token_urlsafe(32)
        self.active[key] = grant
        return key

    def resolve(self, key: str) -> Grant | None:
        g = self.active.get(key)
        return g if g and monotonic() < g.deadline else None

    def revoke(self, key: str) -> None:
        self.active.pop(key, None)
