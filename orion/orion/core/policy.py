"""Runtime policy Orion may adjust about *itself* — safely and reversibly.

The policy is a small JSON file. Orion's self-healing is allowed to change this
(e.g. temporarily disable a capability that keeps failing); it is NOT allowed to
edit code. Everything here is reversible by the user deleting or editing the
file, and every change is explained in the self-heal log.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Policy:
    path: Path
    disabled_capabilities: set[str] = field(default_factory=set)
    notes: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path) -> "Policy":
        p = Path(path)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            return cls(
                path=p,
                disabled_capabilities=set(data.get("disabled_capabilities", [])),
                notes=dict(data.get("notes", {})),
            )
        return cls(path=p)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({
            "disabled_capabilities": sorted(self.disabled_capabilities),
            "notes": self.notes,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    def is_disabled(self, name: str) -> bool:
        return name in self.disabled_capabilities

    def disable(self, name: str, reason: str) -> None:
        self.disabled_capabilities.add(name)
        self.notes[name] = reason

    def enable(self, name: str) -> None:
        self.disabled_capabilities.discard(name)
        self.notes.pop(name, None)
