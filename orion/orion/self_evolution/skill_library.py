"""Dynamic skill library (Voyager / BabyAGI / RSIAgent, bounded).

A candidate skill is a small Python module that defines ``NAME``, ``INTENTS`` and
``handle(params)`` (and optionally ``selftest()``). The pipeline is:

    propose()  -> syntax check -> sandbox self-test -> write a PROPOSAL
    approve()  -> a human promotes the proposal into the approved skills dir
    load_approved() -> approved skills load as capabilities

Orion never promotes a skill on its own: ``propose`` only writes to the
proposals directory. Approved skills run in-process because a person vetted them.
Orion does not author skills from nothing (it has no built-in code model); the
``author`` is whoever/whatever supplied the code — a human, a template, or the
user's own external model. Orion owns the *safe pipeline*, not the code model.
"""

from __future__ import annotations

import importlib.util
import json
import time
from dataclasses import dataclass
from pathlib import Path

from ..core.capability import Capability
from . import sandbox

_SELFTEST_HARNESS = """\
import skill
assert hasattr(skill, 'handle') and callable(skill.handle), 'skill must define handle(params)'
assert isinstance(getattr(skill, 'NAME', None), str) and skill.NAME, 'skill must define NAME'
assert isinstance(getattr(skill, 'INTENTS', None), (list, tuple)), 'skill must define INTENTS'
if hasattr(skill, 'selftest'):
    res = skill.selftest()
    assert res is not False, 'selftest returned False'
print('SELFTEST_OK')
"""


@dataclass
class SkillCandidate:
    name: str
    code: str
    author: str = "external"
    description: str = ""


@dataclass
class SkillProposal:
    name: str
    status: str                 # "awaiting_approval" | "rejected_syntax" | "rejected_selftest"
    path: Path | None
    detail: str = ""

    @property
    def accepted(self) -> bool:
        return self.status == "awaiting_approval"


class SkillLibrary:
    def __init__(self, settings):
        self.settings = settings
        self.proposals_dir = settings.skill_proposals_dir
        self.skills_dir = settings.skills_dir

    # -- propose (autonomous up to, but not including, promotion) ------ #
    def propose(self, candidate: SkillCandidate) -> SkillProposal:
        ok, err = sandbox.check_syntax(candidate.code)
        if not ok:
            return SkillProposal(candidate.name, "rejected_syntax", None, err)

        result = sandbox.run_code(
            _SELFTEST_HARNESS,
            extra_files={"skill.py": candidate.code},
            cpu_seconds=self.settings.sandbox_cpu_seconds,
            mem_mb=self.settings.sandbox_mem_mb,
            timeout=self.settings.sandbox_timeout,
        )
        if not (result.ok and "SELFTEST_OK" in result.stdout):
            return SkillProposal(candidate.name, "rejected_selftest", None,
                                 (result.stderr or result.summary).strip()[:500])

        self.proposals_dir.mkdir(parents=True, exist_ok=True)
        path = self.proposals_dir / f"{candidate.name}.py"
        path.write_text(candidate.code, encoding="utf-8")
        (self.proposals_dir / f"{candidate.name}.json").write_text(json.dumps({
            "name": candidate.name, "author": candidate.author,
            "description": candidate.description, "proposed_at": time.time(),
            "status": "awaiting_approval",
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        return SkillProposal(candidate.name, "awaiting_approval", path)

    # -- human-gated promotion ----------------------------------------- #
    def approve(self, name: str) -> Path:
        src = self.proposals_dir / f"{name}.py"
        if not src.exists():
            raise FileNotFoundError(f"no skill proposal named {name!r}")
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        dest = self.skills_dir / f"{name}.py"
        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        src.unlink()
        (self.proposals_dir / f"{name}.json").unlink(missing_ok=True)
        return dest

    def reject(self, name: str) -> bool:
        removed = False
        for suffix in (".py", ".json"):
            f = self.proposals_dir / f"{name}{suffix}"
            if f.exists():
                f.unlink()
                removed = True
        return removed

    def list_proposals(self) -> list[str]:
        return sorted(p.stem for p in self.proposals_dir.glob("*.py"))

    def list_approved(self) -> list[str]:
        return sorted(p.stem for p in self.skills_dir.glob("*.py"))

    # -- load approved skills as capabilities -------------------------- #
    def load_approved(self, orch) -> list[str]:
        loaded = []
        for path in sorted(self.skills_dir.glob("*.py")):
            mod = self._import(path)
            if mod is None or not hasattr(mod, "handle"):
                continue
            cap = Capability(
                name=getattr(mod, "NAME", path.stem),
                description=getattr(mod, "DESCRIPTION", f"skill: {path.stem}"),
                handler=mod.handle,
                intents=tuple(getattr(mod, "INTENTS", (path.stem,))),
                sensitive=bool(getattr(mod, "SENSITIVE", False)),
                tags=("skill",),
            )
            orch.register(cap)
            loaded.append(cap.name)
        return loaded

    @staticmethod
    def _import(path: Path):
        spec = importlib.util.spec_from_file_location(f"orion_skill_{path.stem}", path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception:
            return None
        return module
