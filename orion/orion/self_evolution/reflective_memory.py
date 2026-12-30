"""Reflective memory (Reef / Reflexio / DSPy / GEPA, bounded).

Turns the outcome log into durable, preventive knowledge: each recurring
failure becomes a short "rule" saved to persistent memory, so future runs can
recall it and avoid repeating the mistake. This loop is fully autonomous and
safe — it only writes notes, it never changes code or configuration.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..learning.diagnostics import diagnose
from ..learning.outcomes import OutcomeStore
from ..memory.store import MemoryStore

_RULE_KIND = "rule"


@dataclass
class Reflection:
    rules_created: list[str]
    rules_existing: list[str]

    def to_dict(self) -> dict:
        return {"rules_created": self.rules_created, "rules_existing": self.rules_existing}


class ReflectiveMemory:
    def __init__(self, store: MemoryStore, outcomes: OutcomeStore):
        self.store = store
        self.outcomes = outcomes

    def _existing_rule_texts(self) -> set[str]:
        return {e.text for e in self.store.all() if e.kind == _RULE_KIND}

    def reflect(self) -> Reflection:
        diag = diagnose(self.outcomes)
        existing = self._existing_rule_texts()
        created, already = [], []
        for f in diag.findings:
            rule = (f"When using '{f.capability}', guard against {f.error_type} "
                    f"({f.count}x): {f.recommendation}.")
            if rule in existing:
                already.append(rule)
                continue
            self.store.remember(rule, kind=_RULE_KIND, origin="reflection",
                                tags=["self_evolution", f.capability, f.error_type])
            created.append(rule)
        return Reflection(rules_created=created, rules_existing=already)

    def rules(self) -> list[str]:
        return sorted(self._existing_rule_texts())
