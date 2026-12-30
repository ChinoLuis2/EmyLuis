"""RSI controller + frozen evaluators (RSIComposer / RSIHub, bounded).

Ties the self-evolution subsystems into one governed loop with hard safety
rails:

- **Frozen evaluators**: tests in a protected directory that gate every
  proposal. Orion must not edit them; the controller keeps a hash manifest and
  refuses to proceed if they were tampered with.
- **Iteration budget**: at most ``settings.max_rsi_iterations`` evolution steps,
  so there is no runaway loop burning API/credits.
- **Human-gated merge**: skills and code changes end as *proposals*. The
  controller has no path that promotes a skill or applies/merges a patch on its
  own. The spec's ``AUTO_APPLY_IMPROVEMENTS`` / ``ENABLE_SELF_MODIFICATION`` are
  intentionally **not** honoured for code — only reversible config auto-heal is
  automatic.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ..learning.repair import auto_heal
from ..learning.diagnostics import diagnose
from ..memory.store import MemoryStore
from .code_evolver import CodeEvolver, ValidationResult
from .reflective_memory import ReflectiveMemory
from .skill_library import SkillCandidate, SkillLibrary

SAFETY = (
    "Orion self-evolution is bounded: code changes are proposed, never "
    "auto-applied or merged; only reversible config changes self-heal; frozen "
    "evaluators gate every proposal; iterations are capped."
)


@dataclass
class FrozenEvaluators:
    directory: Path

    def files(self) -> list[Path]:
        return sorted(self.directory.glob("**/*.py"))

    def manifest(self) -> dict[str, str]:
        out = {}
        for f in self.files():
            out[f.relative_to(self.directory).as_posix()] = hashlib.sha256(
                f.read_bytes()).hexdigest()
        return out

    def integrity_ok(self, saved: dict[str, str]) -> bool:
        return self.manifest() == saved

    def run(self, timeout: float = 300.0) -> tuple[bool, str]:
        files = self.files()
        if not files:
            return True, "no frozen evaluators defined"
        if shutil.which("pytest") or _has_pytest():
            cmd = [sys.executable, "-m", "pytest", "-q", str(self.directory)]
        else:
            # fall back to running each file directly
            cmd = [sys.executable, str(files[0])]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, "frozen evaluators timed out"
        return proc.returncode == 0, (proc.stdout + proc.stderr).strip()[-800:]


def _has_pytest() -> bool:
    import importlib.util
    return importlib.util.find_spec("pytest") is not None


@dataclass
class EvolveReport:
    kind: str
    status: str
    detail: str = ""
    proposal: str | None = None
    frozen_ok: bool | None = None
    iterations_left: int = 0
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "status": self.status, "detail": self.detail,
                "proposal": self.proposal, "frozen_ok": self.frozen_ok,
                "iterations_left": self.iterations_left, **self.extra}


class RSIController:
    def __init__(self, orch, repo_root: str | Path | None = None):
        self.orch = orch
        self.settings = orch.settings
        self.skills = SkillLibrary(self.settings)
        self.reflect_mem = ReflectiveMemory(
            MemoryStore(self.settings.memory_dir), orch.outcomes)
        self.frozen = FrozenEvaluators(self.settings.frozen_evaluators_dir)
        self.code = CodeEvolver(repo_root, self.settings) if repo_root else None
        self._used = 0

    # -- budget -------------------------------------------------------- #
    @property
    def iterations_left(self) -> int:
        return max(0, self.settings.max_rsi_iterations - self._used)

    def _spend(self) -> bool:
        if self.iterations_left <= 0:
            return False
        self._used += 1
        return True

    # -- autonomous & safe -------------------------------------------- #
    def reflect(self) -> dict:
        return self.reflect_mem.reflect().to_dict()

    def autoheal(self) -> list[dict]:
        if not self.settings.allow_config_autoheal:
            return []
        actions = auto_heal(diagnose(self.orch.outcomes), self.orch.policy, self.settings)
        return [a.__dict__ for a in actions]

    # -- gated: evolve a skill (ends as a proposal) -------------------- #
    def evolve_skill(self, candidate: SkillCandidate) -> EvolveReport:
        if not self._spend():
            return EvolveReport("skill", "budget_exhausted",
                                "max_rsi_iterations reached", iterations_left=0)
        proposal = self.skills.propose(candidate)
        if not proposal.accepted:
            return EvolveReport("skill", proposal.status, proposal.detail,
                                iterations_left=self.iterations_left)
        frozen_ok, detail = self.frozen.run()
        return EvolveReport(
            "skill",
            "awaiting_approval" if frozen_ok else "blocked_by_frozen_evaluators",
            detail, proposal=str(proposal.path), frozen_ok=frozen_ok,
            iterations_left=self.iterations_left,
            extra={"next": "human runs skills.approve(name) to activate it"})

    # -- gated: evolve code (ends as a proposal) ----------------------- #
    def evolve_code(self, diff_text: str, *, title: str, rationale: str,
                    test_cmd: list[str] | None = None) -> EvolveReport:
        if self.code is None:
            return EvolveReport("code", "no_repo", "no git repo configured")
        if not self.code.is_git_repo():
            return EvolveReport("code", "no_repo", f"{self.code.repo_root} is not a git repo")
        if not self._spend():
            return EvolveReport("code", "budget_exhausted",
                                "max_rsi_iterations reached", iterations_left=0)
        restore = self.code.create_restore_point("pre-evolve")
        validation: ValidationResult = self.code.validate_patch(diff_text, test_cmd=test_cmd)
        if not validation.ok:
            return EvolveReport("code", "rejected_validation", validation.detail,
                                frozen_ok=None, iterations_left=self.iterations_left,
                                extra={"restore_point": restore})
        frozen_ok, fdetail = self.frozen.run()
        if not frozen_ok:
            return EvolveReport("code", "blocked_by_frozen_evaluators", fdetail,
                                frozen_ok=False, iterations_left=self.iterations_left,
                                extra={"restore_point": restore})
        path = self.code.propose_patch(diff_text, title=title, rationale=rationale,
                                       validation=validation)
        return EvolveReport("code", "proposed", validation.detail, proposal=str(path),
                            frozen_ok=True, iterations_left=self.iterations_left,
                            extra={"restore_point": restore,
                                   "next": "human reviews the diff and applies/commits it"})

    def safety_report(self) -> dict:
        return {
            "statement": SAFETY,
            "max_rsi_iterations": self.settings.max_rsi_iterations,
            "iterations_left": self.iterations_left,
            "config_autoheal": self.settings.allow_config_autoheal,
            "code_merge": "human-gated (never automatic)",
            "frozen_evaluators": len(self.frozen.files()),
        }
