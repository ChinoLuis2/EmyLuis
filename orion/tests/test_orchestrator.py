from orion.core.capability import Capability
from orion.core.orchestrator import Request


def test_routes_to_matching_capability(orch):
    orch.register(Capability("echo", "echoes", lambda p: p.get("x"),
                             intents=("echo", "say")))
    res = orch.handle(Request(intent="please echo this", params={"x": 42}))
    assert res.ok and res.capability == "echo" and res.value == 42


def test_no_capability(orch):
    res = orch.handle(Request(intent="fly to the moon"))
    assert not res.ok and "no capability" in res.error.lower()


def test_failover_to_next_candidate(orch):
    orch.register(Capability("bad", "always fails",
                             lambda p: (_ for _ in ()).throw(RuntimeError("nope")),
                             intents=("work",)))
    orch.register(Capability("good", "works", lambda p: "done", intents=("work",)))
    res = orch.handle(Request(intent="do work"))
    assert res.ok and res.capability == "good"
    assert any(not t.get("ok", True) for t in res.trace)  # bad one was tried


def test_sensitive_requires_confirmation(orch):
    orch.register(Capability("danger", "sensitive op", lambda p: "did it",
                             intents=("danger",), sensitive=True))
    blocked = orch.handle(Request(intent="danger please"))
    assert not blocked.ok and "sensitive" in blocked.error.lower()
    allowed = orch.handle(Request(intent="danger please", confirm=True))
    assert allowed.ok and allowed.value == "did it"


def test_outcomes_recorded(orch):
    orch.register(Capability("ok", "ok", lambda p: 1, intents=("ok",)))
    orch.handle(Request(intent="ok go"))
    stats = orch.outcomes.stats()
    assert stats["ok"].total == 1 and stats["ok"].ok == 1


def test_adaptive_ranking_prefers_reliable(orch, settings):
    # two capabilities for the same intent; seed history: 'reliable' always ok,
    # 'shaky' mostly fails. Ranking should try 'reliable' first.
    from orion.core.errors import Outcome
    for _ in range(5):
        orch.outcomes.record(Outcome("reliable", "task", True, 10.0))
        orch.outcomes.record(Outcome("shaky", "task", False, 10.0))
    orch.register(Capability("shaky", "shaky", lambda p: "s", intents=("task",)))
    orch.register(Capability("reliable", "reliable", lambda p: "r", intents=("task",)))
    ranked = [c.name for c in orch.rank(orch.registry.candidates("task"))]
    assert ranked[0] == "reliable"
