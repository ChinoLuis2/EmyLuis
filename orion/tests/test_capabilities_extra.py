import pytest

from orion.app import build_orion
from orion.capabilities.compute import calc
from orion.capabilities.text import summarize, keywords, text_stats
from orion.core.orchestrator import Request


# --- text ------------------------------------------------------------------ #
def test_summarize_reduces_long_text():
    text = ("Orion routes requests. Orion routes requests to capabilities. "
            "The weather is nice today. Orion learns from outcomes. "
            "Cats are unrelated animals.")
    out = summarize({"text": text, "sentences": 2})
    assert out["reduced"] and len(out["sentences"]) == 2
    assert "Orion" in out["summary"]


def test_summarize_short_text_not_reduced():
    out = summarize({"text": "Only one sentence here.", "sentences": 3})
    assert out["reduced"] is False


def test_keywords_ranks_salient_terms():
    out = keywords({"text": "router router router memory memory knowledge", "limit": 2})
    terms = [k["term"] for k in out["keywords"]]
    assert terms[0] == "router" and "memory" in terms


def test_text_stats():
    out = text_stats({"text": "One two three. Four five."})
    assert out["words"] == 5 and out["sentences"] == 2


# --- compute --------------------------------------------------------------- #
def test_calc_arithmetic():
    assert calc({"expression": "2 + 3 * 4"})["value"] == 14
    assert calc({"expression": "sqrt(16) + 2**3"})["value"] == 12.0


def test_calc_rejects_unsafe():
    with pytest.raises(ValueError):
        calc({"expression": "__import__('os').system('echo hi')"})
    with pytest.raises(ValueError):
        calc({"expression": "open('x')"})


# --- introspection (end to end via orchestrator) --------------------------- #
def test_self_report_lists_capabilities(settings):
    orch = build_orion(settings)
    res = orch.handle(Request(intent="what can you do"))
    assert res.ok
    names = {c["name"] for c in res.value["capabilities"]}
    assert {"summarize", "calc", "self_report", "discover_apis"} <= names
    assert res.value["healthy"] is True


def test_self_maintain_runs(settings):
    orch = build_orion(settings)
    res = orch.handle(Request(intent="maintain"))
    assert res.ok and "diagnosis" in res.value


def test_forget_roundtrip(settings):
    orch = build_orion(settings)
    saved = orch.handle(Request(intent="remember", params={"text": "ephemeral note"}))
    mem_id = saved.value["id"]
    res = orch.handle(Request(intent="forget", params={"id": mem_id}))
    assert res.ok and res.value["removed"] is True


def test_new_capabilities_route_via_cli_intents(settings):
    orch = build_orion(settings)
    # intents route the request; the data for the capability travels in params
    assert orch.handle(Request(intent="calcular",
                               params={"expression": "6*7"})).value["value"] == 42
    r = orch.handle(Request(intent="resumir esto", params={
        "text": "A uno. B dos. C tres. D cuatro. E cinco.", "sentences": 2}))
    assert r.ok and r.capability == "summarize"
