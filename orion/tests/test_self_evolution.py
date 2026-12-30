import subprocess
from pathlib import Path

import pytest

from orion.config import Settings
from orion.app import build_orion, build_controller
from orion.core.orchestrator import Request
from orion.self_evolution import sandbox
from orion.self_evolution.skill_library import SkillCandidate, SkillLibrary
from orion.self_evolution.reflective_memory import ReflectiveMemory
from orion.self_evolution.code_evolver import CodeEvolver
from orion.learning.outcomes import OutcomeStore
from orion.core.errors import Outcome
from orion.memory.store import MemoryStore


GOOD_SKILL = '''
NAME = "greet"
INTENTS = ["greet", "hello", "saludar"]
DESCRIPTION = "greets someone"
def handle(params):
    return {"msg": "hola " + str(params.get("name", "mundo"))}
def selftest():
    return handle({"name": "x"})["msg"] == "hola x"
'''

BAD_SYNTAX = "def handle(params) return 1\n"

BAD_SELFTEST = '''
NAME = "bad"
INTENTS = ["bad"]
def handle(params):
    return 1
def selftest():
    return False
'''


# --- sandbox --------------------------------------------------------------- #
def test_sandbox_runs_good_code():
    r = sandbox.run_code("print('hi'); print(2+2)")
    assert r.ok and "hi" in r.stdout and "4" in r.stdout


def test_sandbox_reports_failure():
    r = sandbox.run_code("raise SystemExit(3)")
    assert not r.ok and r.returncode == 3


def test_sandbox_wall_timeout():
    r = sandbox.run_code("import time; time.sleep(5)", timeout=1.0)
    assert r.timed_out and not r.ok


def test_check_syntax():
    assert sandbox.check_syntax("x = 1")[0] is True
    assert sandbox.check_syntax("def f(:" )[0] is False


# --- skill library --------------------------------------------------------- #
def test_skill_propose_accepts_valid(settings):
    lib = SkillLibrary(settings)
    p = lib.propose(SkillCandidate("greet", GOOD_SKILL))
    assert p.accepted and p.path.exists()
    assert "greet" in lib.list_proposals()


def test_skill_propose_rejects_bad_syntax(settings):
    p = SkillLibrary(settings).propose(SkillCandidate("broken", BAD_SYNTAX))
    assert p.status == "rejected_syntax"


def test_skill_propose_rejects_failing_selftest(settings):
    p = SkillLibrary(settings).propose(SkillCandidate("bad", BAD_SELFTEST))
    assert p.status == "rejected_selftest"


def test_skill_approve_and_load(settings):
    lib = SkillLibrary(settings)
    lib.propose(SkillCandidate("greet", GOOD_SKILL))
    assert "greet" not in lib.list_approved()          # not active yet
    lib.approve("greet")
    assert "greet" in lib.list_approved()
    orch = build_orion(settings)                        # approved skills auto-load
    res = orch.handle(Request(intent="saludar", params={"name": "Pedro"}))
    assert res.ok and res.value["msg"] == "hola Pedro"


def test_skill_reject(settings):
    lib = SkillLibrary(settings)
    lib.propose(SkillCandidate("greet", GOOD_SKILL))
    assert lib.reject("greet") is True
    assert "greet" not in lib.list_proposals()


# --- reflective memory ----------------------------------------------------- #
def test_reflection_creates_preventive_rules(settings):
    out = OutcomeStore(settings.outcomes_path)
    for _ in range(4):
        out.record(Outcome("cap", "i", False, 1.0, error_type="TimeoutError"))
    rm = ReflectiveMemory(MemoryStore(settings.memory_dir), out)
    first = rm.reflect()
    assert first.rules_created and not first.rules_existing
    second = rm.reflect()                               # idempotent
    assert not second.rules_created and second.rules_existing


# --- code evolver (temp git repo) ------------------------------------------ #
@pytest.fixture
def git_repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    def g(*a):
        return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a],
                              cwd=root, capture_output=True, text=True)
    g("init", "-q")
    (root / "f.txt").write_text("line1\n", encoding="utf-8")
    g("add", "."); g("commit", "-q", "-m", "init")
    return root, g


def test_restore_point_and_validate(settings, git_repo):
    root, g = git_repo
    ev = CodeEvolver(root, settings)
    assert ev.is_git_repo()
    tag = ev.create_restore_point("test")
    assert tag in ev.list_restore_points()
    # build a real diff, then revert so the tree is clean before validating
    (root / "f.txt").write_text("line1\nline2\n", encoding="utf-8")
    diff = g("diff").stdout
    g("checkout", "--", ".")
    res = ev.validate_patch(diff)
    assert res.applies and res.ok
    # working tree untouched by validation
    assert (root / "f.txt").read_text() == "line1\n"


def test_validate_rejects_bad_patch(settings, git_repo):
    root, _ = git_repo
    ev = CodeEvolver(root, settings)
    res = ev.validate_patch("not a real diff\n")
    assert not res.applies


def test_apply_locally_requires_confirm(settings, git_repo):
    root, _ = git_repo
    ev = CodeEvolver(root, settings)
    with pytest.raises(PermissionError):
        ev.apply_locally("x", confirm=False)


# --- rsi controller -------------------------------------------------------- #
def test_controller_evolve_skill_is_gated(settings):
    orch = build_orion(settings)
    ctrl = build_controller(orch)
    rep = ctrl.evolve_skill(SkillCandidate("greet", GOOD_SKILL))
    assert rep.status == "awaiting_approval"            # proposal, NOT activated
    assert rep.frozen_ok is True and rep.proposal
    assert "greet" not in SkillLibrary(settings).list_approved()


def test_controller_budget_exhausts(tmp_path):
    s = Settings(home=tmp_path, max_rsi_iterations=1).ensure_dirs()
    orch = build_orion(s)
    ctrl = build_controller(orch)
    assert ctrl.evolve_skill(SkillCandidate("a", GOOD_SKILL)).status == "awaiting_approval"
    assert ctrl.evolve_skill(SkillCandidate("b", GOOD_SKILL)).status == "budget_exhausted"


def test_frozen_evaluators_block_bad(settings):
    # a failing frozen evaluator must block the proposal
    (settings.frozen_evaluators_dir / "test_frozen.py").write_text(
        "def test_must_hold():\n    assert False\n", encoding="utf-8")
    orch = build_orion(settings)
    ctrl = build_controller(orch)
    rep = ctrl.evolve_skill(SkillCandidate("greet", GOOD_SKILL))
    assert rep.status == "blocked_by_frozen_evaluators" and rep.frozen_ok is False


def test_safety_report(settings):
    ctrl = build_controller(build_orion(settings))
    rep = ctrl.safety_report()
    assert rep["code_merge"] == "human-gated (never automatic)"
