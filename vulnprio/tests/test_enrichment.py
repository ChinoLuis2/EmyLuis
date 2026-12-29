import importlib
import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VULNPRIO_DATABASE_URL", f"sqlite:///{tmp_path/'t.db'}")
    monkeypatch.setenv("VULNPRIO_DATA_DIR", str(tmp_path / "data"))
    for mod in ("app.config", "app.db", "app.models", "app.enrichment",
                "app.scoring", "app.service", "app.main"):
        importlib.reload(importlib.import_module(mod))
    import app.main as main
    with TestClient(main.app) as c:
        yield c


def _ingest(client, payload):
    files = {"file": ("f.json", json.dumps(payload), "application/json")}
    return client.post("/api/ingest/generic", files=files).json()


def test_kev_upload_floors_score(client):
    # A low-severity finding with a CVE that later appears in KEV must jump up.
    _ingest(client, [{"title": "Old bug", "cve": "CVE-2021-44228",
                      "cvss_base": 3.0, "asset_identifier": "lab.local"}])
    before = client.get("/api/findings").json()[0]
    assert before["priority_score"] < 85

    kev = {"vulnerabilities": [{"cveID": "CVE-2021-44228"}]}
    files = {"file": ("kev.json", json.dumps(kev), "application/json")}
    res = client.post("/api/enrichment/kev", files=files).json()
    assert res["enriched"] == 1
    assert res["kev_entries"] == 1

    after = client.get("/api/findings").json()[0]
    assert after["kev"] is True
    assert after["priority_score"] >= 85


def test_epss_csv_upload_updates_score(client):
    _ingest(client, [{"title": "RCE", "cve": "CVE-2022-1234",
                      "cvss_base": 7.0, "asset_identifier": "lab.local"}])
    csv = "cve,epss,percentile\nCVE-2022-1234,0.90,0.99\n"
    files = {"file": ("epss.csv", csv, "text/csv")}
    res = client.post("/api/enrichment/epss", files=files).json()
    assert res["epss_entries"] == 1
    after = client.get("/api/findings").json()[0]
    assert after["epss"] == 0.90
