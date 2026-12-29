from app.ingest.base import ADAPTERS
from app.ingest.generic import GenericAdapter
from app.ingest.sarif import SarifAdapter


def test_adapters_registered():
    assert "sarif" in ADAPTERS
    assert "generic" in ADAPTERS


def test_generic_parse_basic():
    items = GenericAdapter().parse([
        {"title": "SQLi", "cve": "CVE-2021-1234", "cvss_base": 9.1,
         "asset_identifier": "https://lab.local/login", "extra_key": "kept"},
    ])
    assert len(items) == 1
    f = items[0]
    assert f.cve == "CVE-2021-1234"
    assert f.cvss_base == 9.1
    assert f.raw["extra_key"] == "kept"


def test_generic_accepts_wrapped_object():
    items = GenericAdapter().parse({"findings": [{"title": "X"}]})
    assert len(items) == 1
    assert items[0].title == "X"


def test_sarif_parse_extracts_cve_and_severity():
    doc = {
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "semgrep", "rules": [
                {"id": "r1",
                 "shortDescription": {"text": "Outdated lib CVE-2022-9999"},
                 "properties": {"tags": ["CVE-2022-9999"], "security-severity": "8.8"}},
            ]}},
            "results": [{
                "ruleId": "r1",
                "level": "error",
                "message": {"text": "vulnerable dependency"},
                "locations": [{"physicalLocation": {
                    "artifactLocation": {"uri": "pkg/app.py"},
                    "region": {"startLine": 42}}}],
            }],
        }],
    }
    items = SarifAdapter().parse(doc)
    assert len(items) == 1
    f = items[0]
    assert f.cve == "CVE-2022-9999"
    assert f.cvss_base == 8.8
    assert f.source_tool == "semgrep"
    assert f.asset_identifier == "pkg/app.py:42"
