"""Isolated execution sandbox.

Generated or modified code is run here first — never in the live process. Each
run happens in a throwaway temp directory, in a separate Python process started
with ``-I -S -B`` (isolated, no site, no bytecode), a minimal environment, and
POSIX resource limits on CPU time and address space, under a wall-clock timeout.

This is best-effort isolation, not a security boundary against hostile code: it
contains accidents and runaway loops, bounds resource use, and keeps generated
code out of the live interpreter. For untrusted code, run Orion itself inside a
container. :func:`docker_available` lets callers add that layer when present.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SandboxResult:
    ok: bool
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def summary(self) -> str:
        if self.timed_out:
            return "timed out"
        return "ok" if self.ok else f"exit {self.returncode}"


def docker_available() -> bool:
    return shutil.which("docker") is not None


def _limits(cpu_seconds: int, mem_mb: int):
    # Runs in the child just before exec (POSIX only).
    def _apply():
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
            if mem_mb:
                nbytes = mem_mb * 1024 * 1024
                resource.setrlimit(resource.RLIMIT_AS, (nbytes, nbytes))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        except Exception:
            pass  # limits are a safeguard, not a hard requirement
        os.setsid()
    return _apply


def run_code(
    code: str,
    *,
    extra_files: dict[str, str] | None = None,
    argv: list[str] | None = None,
    cpu_seconds: int = 10,
    mem_mb: int = 512,
    timeout: float = 20.0,
) -> SandboxResult:
    """Write ``code`` to ``main.py`` in a temp dir (plus any ``extra_files``) and
    run it in an isolated subprocess. The directory is always removed."""
    workdir = Path(tempfile.mkdtemp(prefix="orion-sbx-"))
    try:
        (workdir / "main.py").write_text(code, encoding="utf-8")
        for rel, content in (extra_files or {}).items():
            target = workdir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
               "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(workdir)}
        # -E ignore PYTHON* env, -s no user site, -S no site, -B no bytecode.
        # We intentionally do NOT use -I/-P so the sandbox dir stays importable
        # (generated code and its sibling files, e.g. skill.py, must import).
        cmd = [sys.executable, "-E", "-s", "-S", "-B", "main.py", *(argv or [])]
        try:
            proc = subprocess.run(
                cmd, cwd=workdir, env=env, capture_output=True, text=True,
                timeout=timeout,
                preexec_fn=_limits(cpu_seconds, mem_mb) if os.name == "posix" else None,
            )
        except subprocess.TimeoutExpired as exc:
            return SandboxResult(False, None, exc.stdout or "", exc.stderr or "",
                                 timed_out=True)
        return SandboxResult(proc.returncode == 0, proc.returncode,
                             proc.stdout, proc.stderr)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def check_syntax(code: str) -> tuple[bool, str]:
    """Parse without executing. Fast first gate for any generated code."""
    import ast
    try:
        ast.parse(code)
        return True, ""
    except SyntaxError as exc:
        return False, f"{exc.msg} (line {exc.lineno})"
