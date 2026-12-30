"""Bounded self-repair.

Two clearly-separated powers:

1. ``auto_heal`` — may take only **safe, reversible, config-level** actions on
   Orion's own runtime policy (e.g. temporarily disable a capability that keeps
   raising import errors). It never edits code and never touches anything
   outside the Orion home directory. Every action is returned and logged.

2. ``propose_repairs`` — for anything deeper (a code fix, a dependency install,
   a credential), it writes a human-readable *proposal* to the proposals
   directory. A human reviews and applies it. Orion does not self-modify code.

This is the deliberate ceiling on Orion's autonomy: it heals its own operation,
but changes to its code or the outside world always pass through a person.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

from ..config import Settings
from ..core.policy import Policy
from .diagnostics import Diagnosis

# Error types Orion is allowed to self-heal by disabling the capability.
_AUTO_DISABLE_ERRORS = {"ModuleNotFoundError", "ImportError", "CircuitOpen"}


@dataclass
class HealAction:
    action: str
    capability: str
    reason: str
    ts: float


def auto_heal(diagnosis: Diagnosis, policy: Policy, settings: Settings) -> list[HealAction]:
    """Apply only safe, reversible policy changes. Returns actions taken."""
    actions: list[HealAction] = []
    for f in diagnosis.findings:
        if f.error_type in _AUTO_DISABLE_ERRORS and not policy.is_disabled(f.capability):
            reason = f"auto-disabled after {f.count}x {f.error_type}: {f.recommendation}"
            policy.disable(f.capability, reason)
            actions.append(HealAction("disable_capability", f.capability, reason, time.time()))
    if actions:
        policy.save()
        _append_log(settings, actions)
    return actions


def _append_log(settings: Settings, actions: list[HealAction]) -> None:
    log = settings.home / "self_heal.log.jsonl"
    with log.open("a", encoding="utf-8") as fh:
        for a in actions:
            fh.write(json.dumps(a.__dict__, ensure_ascii=False) + "\n")


def propose_repairs(diagnosis: Diagnosis, settings: Settings) -> list[Path]:
    """Write a reviewable repair proposal per finding. Returns the file paths."""
    settings.proposals_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for i, f in enumerate(diagnosis.findings, 1):
        path = settings.proposals_dir / f"{stamp}-{i:02d}-{f.capability}.md"
        path.write_text(
            f"# Repair proposal — {f.capability}\n\n"
            f"- **Error type:** `{f.error_type}`\n"
            f"- **Occurrences:** {f.count}\n"
            f"- **Recommendation:** {f.recommendation}\n\n"
            "## Suggested next step\n"
            "Review the capability's handler and dependencies. If this is a code\n"
            "change, apply it here and re-run the tests. Orion will not edit code\n"
            "automatically; this proposal is for a human to act on.\n\n"
            "## Status\n- [ ] reviewed\n- [ ] applied\n",
            encoding="utf-8",
        )
        written.append(path)
    return written
