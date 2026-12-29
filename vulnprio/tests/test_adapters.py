from app.ingest.base import ADAPTERS
from app.ingest.nuclei import NucleiAdapter
from app.ingest.trivy import TrivyAdapter


def test_new_adapters_registered():
    assert {"nuclei", "trivy"} <= set(ADAPTERS)


def test_nuclei_parse():
    data = [{
        "template-id": "CVE-2021-44228",
        "info": {"name": "Apache Log4j RCE", "severity": "critical",
                 "description": "Log4Shell",
                 "classification": {"cve-id": ["CVE-2021-44228"], "cvss-score": 10.0}},
        "host": "https://lab.local",
        "matched-at": "https://lab.local/api",
    }]
    items = NucleiAdapter().parse(data)
    assert len(items) == 1
    f = items[0]
    assert f.cve == "CVE-2021-44228"
    assert f.cvss_base == 10.0
    assert f.source_tool == "nuclei"
    assert f.asset_identifier == "https://lab.local"


def test_nuclei_severity_fallback_when_no_score():
    data = [{"template-id": "x", "info": {"name": "n", "severity": "high"},
             "host": "h"}]
    items = NucleiAdapter().parse(data)
    assert items[0].cvss_base == 8.0  # SEVERITY_TO_CVSS["high"]
    assert items[0].cve is None


def test_trivy_parse_prefers_nvd_v3():
    data = {
        "ArtifactName": "myimage:latest",
        "Results": [{
            "Target": "myimage (debian 12)",
            "Vulnerabilities": [{
                "VulnerabilityID": "CVE-2023-0001",
                "Severity": "HIGH",
                "Title": "openssl flaw",
                "PkgName": "openssl",
                "InstalledVersion": "3.0.1",
                "CVSS": {"redhat": {"V3Score": 7.0}, "nvd": {"V3Score": 8.8}},
            }],
        }],
    }
    items = TrivyAdapter().parse(data)
    assert len(items) == 1
    f = items[0]
    assert f.cve == "CVE-2023-0001"
    assert f.cvss_base == 8.8  # nvd preferred over redhat
    assert f.asset_identifier == "myimage (debian 12)"
    assert "openssl" in f.evidence


def test_trivy_handles_no_vulns():
    assert TrivyAdapter().parse({"Results": [{"Target": "t"}]}) == []
