"""Application factory and maintenance loop for Orion.

``build_orion()`` assembles a ready orchestrator with every available capability.
``maintain()`` is the self-care routine: diagnose from the outcome log, apply
safe self-healing, and write proposals for anything that needs a human.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .capabilities import (
    register_builtin,
    register_compute,
    register_external,
    register_introspection,
    register_text,
)
from .config import Settings, load_settings
from .core.orchestrator import Orchestrator
from .learning.diagnostics import diagnose
from .learning.repair import auto_heal, propose_repairs


def build_orion(settings: Settings | None = None) -> Orchestrator:
    orch = Orchestrator(settings=settings or load_settings())
    register_builtin(orch)
    register_text(orch)
    register_compute(orch)
    register_introspection(orch)
    register_external(orch)
    # Human-approved skills (if any) load as ordinary capabilities.
    from .self_evolution.skill_library import SkillLibrary
    SkillLibrary(orch.settings).load_approved(orch)
    return orch


def build_controller(orch: Orchestrator, repo_root: str | None = None):
    """Build the bounded self-evolution controller for this orchestrator."""
    from .self_evolution.rsi_controller import RSIController
    return RSIController(orch, repo_root=repo_root)


@dataclass
class MaintenanceReport:
    diagnosis: dict
    healed: list[dict]
    proposals: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {"diagnosis": self.diagnosis, "healed": self.healed, "proposals": self.proposals}


def maintain(orch: Orchestrator) -> MaintenanceReport:
    """Run one self-maintenance pass. Safe to call periodically."""
    diag = diagnose(orch.outcomes)
    healed = auto_heal(diag, orch.policy, orch.settings)
    proposals = propose_repairs(diag, orch.settings) if not diag.healthy else []
    return MaintenanceReport(
        diagnosis=diag.to_dict(),
        healed=[a.__dict__ for a in healed],
        proposals=[str(p) for p in proposals],
    )
