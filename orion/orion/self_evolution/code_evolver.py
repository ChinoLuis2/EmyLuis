"""Code evolver (SIA / BerriAI / Prime Agent / RSIm, bounded).

Produces *proposals*, never merges. Its powers:

- ``create_restore_point`` — tag the current HEAD so any later change is trivially
  reversible.
- ``validate_patch`` — apply a unified diff in a throwaway ``git worktree`` and run
  the tests there, so the live working tree is never touched.
- ``propose_patch`` — write the diff plus a rationale to the patch-proposals dir
  for a human to review and apply.

There is deliberately **no** method that commits, merges or pushes on its own.
``apply_locally`` exists only for a human-confirmed apply to the working tree
(after a restore point), and it still does not commit, merge or push.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

_RESTORE_PREFIX = "orion-restore/"


@dataclass
class ValidationResult:
    applies: bool
    tests_ok: bool | None      # None if tests were not run
    detail: str

    @property
    def ok(self) -> bool:
        return self.applies and (self.tests_ok is not False)


class CodeEvolver:
    def __init__(self, repo_root: str | Path, settings):
        self.repo_root = Path(repo_root).resolve()
        self.settings = settings

    def _git(self, *args: str, cwd: Path | None = None,
             timeout: float = 60.0) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=str(cwd or self.repo_root),
                              capture_output=True, text=True, timeout=timeout)

    def is_git_repo(self) -> bool:
        r = self._git("rev-parse", "--is-inside-work-tree")
        return r.returncode == 0 and r.stdout.strip() == "true"

    # -- restore points ------------------------------------------------ #
    def create_restore_point(self, label: str = "auto") -> str:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", label).strip("-") or "auto"
        tag = f"{_RESTORE_PREFIX}{safe}-{int(time.time())}"
        r = self._git("tag", tag)
        if r.returncode != 0:
            raise RuntimeError(f"could not create restore point: {r.stderr.strip()}")
        return tag

    def list_restore_points(self) -> list[str]:
        r = self._git("tag", "--list", f"{_RESTORE_PREFIX}*")
        return [t for t in r.stdout.splitlines() if t.strip()]

    # -- sandboxed validation (never touches the live tree) ------------ #
    def validate_patch(self, diff_text: str, *, test_cmd: list[str] | None = None,
                       test_timeout: float = 300.0) -> ValidationResult:
        worktree = Path(tempfile.mkdtemp(prefix="orion-wt-"))
        patch_file = worktree.with_suffix(".diff")
        patch_file.write_text(diff_text, encoding="utf-8")
        try:
            add = self._git("worktree", "add", "--detach", str(worktree))
            if add.returncode != 0:
                return ValidationResult(False, None,
                                        f"worktree add failed: {add.stderr.strip()}")
            check = self._git("apply", "--check", str(patch_file), cwd=worktree)
            if check.returncode != 0:
                return ValidationResult(False, None,
                                        f"patch does not apply: {check.stderr.strip()}")
            self._git("apply", str(patch_file), cwd=worktree)
            if not test_cmd:
                return ValidationResult(True, None, "patch applies cleanly (no tests run)")
            try:
                proc = subprocess.run(test_cmd, cwd=str(worktree), capture_output=True,
                                      text=True, timeout=test_timeout)
            except subprocess.TimeoutExpired:
                return ValidationResult(True, False, "tests timed out")
            ok = proc.returncode == 0
            tail = (proc.stdout + proc.stderr).strip()[-800:]
            return ValidationResult(True, ok, tail)
        finally:
            self._git("worktree", "remove", "--force", str(worktree))
            shutil.rmtree(worktree, ignore_errors=True)
            patch_file.unlink(missing_ok=True)

    # -- proposal (human reviews & applies) ---------------------------- #
    def propose_patch(self, diff_text: str, *, title: str, rationale: str,
                      validation: ValidationResult | None = None) -> Path:
        self.settings.patch_proposals_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "patch"
        base = self.settings.patch_proposals_dir / f"{stamp}-{slug}"
        base.with_suffix(".diff").write_text(diff_text, encoding="utf-8")
        v = ""
        if validation is not None:
            v = (f"- applies: {validation.applies}\n"
                 f"- tests_ok: {validation.tests_ok}\n"
                 f"- detail: {validation.detail}\n\n")
        base.with_suffix(".md").write_text(
            f"# Patch proposal — {title}\n\n"
            f"## Rationale\n{rationale}\n\n"
            f"## Validation\n{v}"
            "## How to apply (human)\n"
            f"```\ngit apply {base.with_suffix('.diff').name}\n```\n"
            "Review the diff, run the tests, then commit if you agree. Orion will\n"
            "not apply, commit, merge or push this on its own.\n",
            encoding="utf-8")
        return base.with_suffix(".diff")

    # -- human-confirmed local apply (no commit/merge/push) ------------ #
    def apply_locally(self, diff_text: str, *, confirm: bool) -> str:
        if not confirm:
            raise PermissionError("apply_locally requires explicit human confirm=True")
        tag = self.create_restore_point("pre-apply")
        patch_file = Path(tempfile.mkstemp(suffix=".diff")[1])
        try:
            patch_file.write_text(diff_text, encoding="utf-8")
            r = self._git("apply", str(patch_file))
            if r.returncode != 0:
                raise RuntimeError(f"apply failed (restore point {tag}): {r.stderr.strip()}")
            return (f"Applied to working tree only (not committed). Restore point: {tag}. "
                    f"Review, then commit yourself if you agree.")
        finally:
            patch_file.unlink(missing_ok=True)
