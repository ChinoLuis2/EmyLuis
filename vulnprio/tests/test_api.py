import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Fresh SQLite DB per test session, before importing app modules.
    monkeypatch.setenv("VULNPRIO_DATABASE_URL", f"sqlite:///{tmp_path/'t.db'}")
    import app.config as config
    importlib.reload(config)
    import app.db as db
    importlib.reload(db)
    import app.models as models
    importlib.reload(models)
    import app.service as service
    importlib.reload(service)
    import app.main as main
    importlib.reload(main)
    with TestClient(main.app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert "sarif" in r.json()["adapters"]


def test_ingest_and_prioritize(client):
    payload = [
        {"title": "Weak TLS", "cvss_base": 4.0, "asset_identifier": "a.lab"},
        {"title": "RCE", "cve": "CVE-2021-1", "cvss_base": 9.8, "epss": 0.9,
         "asset_identifier": "b.lab"},
    ]
    files = {"file": ("f.json", __import__("json").dumps(payload), "application/json")}
    r = client.post("/api/ingest/generic", files=files)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] == 2

    findings = client.get("/api/findings").json()
    # Sorted by priority: the RCE must rank above weak TLS.
    assert findings[0]["title"] == "RCE"
    assert findings[0]["priority_score"] > findings[1]["priority_score"]


def test_dedup_on_reingest(client):
    payload = [{"title": "Dup", "cve": "CVE-2020-1", "cvss_base": 5.0,
                "asset_identifier": "x.lab", "source_tool": "manual"}]
    js = __import__("json").dumps(payload)
    files = {"file": ("f.json", js, "application/json")}
    first = client.post("/api/ingest/generic", files=files).json()
    files = {"file": ("f.json", js, "application/json")}
    second = client.post("/api/ingest/generic", files=files).json()
    assert first["created"] == 1
    assert second["created"] == 0 and second["updated"] == 1
    assert len(client.get("/api/findings").json()) == 1
