"""The Capability abstraction.

A capability is a named, self-describing unit of work Orion can route to. Keeping
them uniform lets the orchestrator rank, retry and fail over between them without
knowing their internals, and lets new ones (including adapters to external
projects) plug in without touching the core.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

Handler = Callable[[dict], Any]


@dataclass
class Capability:
    name: str
    description: str
    handler: Handler
    intents: tuple[str, ...] = ()        # intent keywords this capability serves
    sensitive: bool = False              # requires explicit human confirmation
    available: Callable[[], bool] | None = None  # runtime availability probe
    tags: tuple[str, ...] = ()
    _meta: dict = field(default_factory=dict)

    def is_available(self) -> bool:
        try:
            return self.available() if self.available else True
        except Exception:
            return False

    def matches(self, intent: str) -> bool:
        intent = intent.lower()
        return any(k in intent or intent in k for k in self.intents)

    def __call__(self, params: dict) -> Any:
        return self.handler(params or {})
