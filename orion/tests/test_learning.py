from orion.core.errors import Outcome
from orion.core.policy import Policy
from orion.learning.outcomes import OutcomeStore
from orion.learning.diagnostics import diagnose
from orion.learning.repair import auto_heal, propose_repairs


def _store(tmp_path):
    return OutcomeStore(tmp_path / "outcomes.jsonl")


def test_stats_and_ranking_score(tmp_path):
    s = _store(tmp_path)
    for _ in range(4):
        s.record(Outcome("a", "i", True, 5.0))
    s.record(Outcome("a", "i", False, 5.0))
    st = s.stats()["a"]
    assert st.total == 5 and st.ok == 4
    assert 0.0 < s.ranking_score("a", min_samples=3) <= 1.0
    # under-sampled capability gets the optimistic prior
    assert s.ranking_score("unknown", min_samples=3) == 0.7


def test_failure_clusters_and_diagnosis(tmp_path):
    s = _store(tmp_path)
    for _ in range(4):
        s.record(Outcome("cap", "i", False, 1.0, error_type="ModuleNotFoundError"))
    diag = diagnose(s, fail_threshold=3)
    assert not diag.healthy
    assert diag.findings[0].capability == "cap"
    assert diag.findings[0].error_type == "ModuleNotFoundError"


def test_auto_heal_disables_flapping_capability(tmp_path, settings):
    s = OutcomeStore(settings.outcomes_path)
    for _ in range(5):
        s.record(Outcome("flaky", "i", False, 1.0, error_type="ImportError"))
    diag = diagnose(s)
    policy = Policy.load(settings.policy_path)
    actions = auto_heal(diag, policy, settings)
    assert actions and actions[0].capability == "flaky"
    assert Policy.load(settings.policy_path).is_disabled("flaky")


def test_propose_repairs_writes_files(tmp_path, settings):
    s = OutcomeStore(settings.outcomes_path)
    for _ in range(4):
        s.record(Outcome("cap", "i", False, 1.0, error_type="ValueError"))
    paths = propose_repairs(diagnose(s), settings)
    assert paths and paths[0].exists()
    assert "Repair proposal" in paths[0].read_text(encoding="utf-8")


def test_healthy_when_no_failures(tmp_path):
    s = _store(tmp_path)
    s.record(Outcome("a", "i", True, 1.0))
    assert diagnose(s).healthy
