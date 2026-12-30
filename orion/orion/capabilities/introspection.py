"""Introspection capabilities — Orion reasoning about itself.

``self_report`` describes what Orion can do and how healthy each capability is;
``self_maintain`` runs one self-care pass (diagnose + bounded self-heal +
proposals). Both are registered with a closure over the orchestrator.
"""

from __future__ import annotations

from ..core.capability import Capability
from ..learning.diagnostics import diagnose


def register_introspection(orch) -> list[str]:

    def self_report(_params: dict) -> dict:
        stats = orch.outcomes.stats()
        caps = []
        for c in orch.registry.all():
            s = stats.get(c.name)
            caps.append({
                "name": c.name,
                "description": c.description,
                "sensitive": c.sensitive,
                "available": c.is_available(),
                "disabled_by_policy": orch.policy.is_disabled(c.name),
                "calls": s.total if s else 0,
                "success_rate": round(s.success_rate, 3) if s else None,
                "breaker": orch.breaker.state(c.name),
            })
        diag = diagnose(orch.outcomes)
        return {
            "capabilities": caps,
            "health": diag.summary,
            "healthy": diag.healthy,
            "disabled": sorted(orch.policy.disabled_capabilities),
        }

    def self_maintain(_params: dict) -> dict:
        from ..app import maintain  # lazy import to avoid an import cycle
        return maintain(orch).to_dict()

    caps = [
        Capability("self_report", "Report Orion's own capabilities and health.",
                   self_report, intents=("self report", "what can you do", "capabilities",
                                         "status", "estado", "que podes hacer", "diagnostico")),
        Capability("self_maintain", "Run a self-maintenance pass (diagnose + heal + propose).",
                   self_maintain, intents=("maintain", "self heal", "mantenimiento",
                                           "repair", "autorreparar")),
    ]
    for c in caps:
        orch.register(c)
    return [c.name for c in caps]
