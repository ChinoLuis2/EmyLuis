"""Capability registry: the catalogue the orchestrator routes over."""

from __future__ import annotations

from .capability import Capability
from .errors import NoCapability


class Registry:
    def __init__(self) -> None:
        self._caps: dict[str, Capability] = {}

    def register(self, cap: Capability) -> Capability:
        self._caps[cap.name] = cap
        return cap

    def add(self, name: str, description: str, handler, **kw) -> Capability:
        return self.register(Capability(name=name, description=description,
                                        handler=handler, **kw))

    def get(self, name: str) -> Capability:
        if name not in self._caps:
            raise NoCapability(f"no capability named {name!r}")
        return self._caps[name]

    def all(self) -> list[Capability]:
        return list(self._caps.values())

    def available(self) -> list[Capability]:
        return [c for c in self._caps.values() if c.is_available()]

    def candidates(self, intent: str) -> list[Capability]:
        """Available capabilities whose declared intents match, plus any
        explicitly named by ``capability:<name>`` in the intent string."""
        named = None
        if intent.startswith("capability:"):
            named = intent.split(":", 1)[1].strip()
        out = []
        for c in self.available():
            if named is not None:
                if c.name == named:
                    out.append(c)
            elif c.matches(intent):
                out.append(c)
        return out
