from orion.app import build_orion, maintain
from orion.core.orchestrator import Request


def test_build_registers_builtin_capabilities(settings):
    orch = build_orion(settings)
    names = {c.name for c in orch.registry.available()}
    assert {"discover_apis", "remember", "recall", "search_knowledge"} <= names


def test_end_to_end_memory_roundtrip(settings):
    orch = build_orion(settings)
    orch.handle(Request(intent="remember this", params={
        "text": "the user prefers the Python programming language", "kind": "intent"}))
    res = orch.handle(Request(intent="recall", params={"query": "which programming language"}))
    assert res.ok and any("Python" in e["text"] for e in res.value)


def test_discover_apis_via_orchestrator(settings):
    orch = build_orion(settings)
    res = orch.handle(Request(intent="find an api", params={"auth": "No Auth", "limit": 3}))
    assert res.ok and res.value["results"]


def test_maintain_is_safe_on_healthy_system(settings):
    orch = build_orion(settings)
    orch.handle(Request(intent="find an api", params={"limit": 1}))
    report = maintain(orch)
    assert report.diagnosis["healthy"] is True
    assert report.healed == [] and report.proposals == []
