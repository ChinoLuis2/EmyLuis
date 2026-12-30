"""Adapters to the separately-cloned agent projects.

Orion does not merge those repos; it *detects* and *bridges* to them. Each
adapter declares how to tell whether its project is installed (an import probe)
and how to invoke it. If a project is absent, its capability simply does not
register — the system degrades gracefully. Security/offensive tooling is
deliberately excluded here.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import Callable

from ..core.capability import Capability


def _importable(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


@dataclass
class ExternalAdapter:
    name: str
    description: str
    module: str                      # python module that signals availability
    intents: tuple[str, ...]
    build_handler: Callable[[], Callable[[dict], object]]
    sensitive: bool = False

    def available(self) -> bool:
        return _importable(self.module)


def _browser_use_handler():
    # Imported lazily so this module never hard-depends on browser-use.
    def handler(p: dict):
        import browser_use  # noqa: F401
        return {
            "note": "browser-use is installed. Wire your task to its Agent API.",
            "task": p.get("task"),
            "module": getattr(browser_use, "__file__", "browser_use"),
        }
    return handler


# Registry of benign, optional external capabilities.
ADAPTERS: list[ExternalAdapter] = [
    ExternalAdapter(
        name="web_automation",
        description="Automate a browser task (via browser-use, if installed).",
        module="browser_use",
        intents=("browse", "web", "navigate", "scrape", "website", "click"),
        build_handler=_browser_use_handler,
        sensitive=True,   # acts on the web on the user's behalf -> confirmation
    ),
]


def register_external(orch) -> dict[str, list[str]]:
    """Register every available external adapter. Returns {registered, skipped}."""
    registered, skipped = [], []
    for a in ADAPTERS:
        if a.available():
            orch.register(Capability(
                name=a.name, description=a.description, intents=a.intents,
                handler=a.build_handler(), sensitive=a.sensitive,
                available=a.available, tags=("external",),
            ))
            registered.append(a.name)
        else:
            skipped.append(a.name)
    return {"registered": registered, "skipped": skipped}
