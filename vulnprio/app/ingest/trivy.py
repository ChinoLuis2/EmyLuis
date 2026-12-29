"""Trivy ingestion.

Trivy JSON (`trivy ... -f json`) is an object with a `Results` array; each result
has a `Target` and a `Vulnerabilities` array:

    {"ArtifactName": "...", "Results": [{"Target": "...",
      "Vulnerabilities": [{"VulnerabilityID": "CVE-...", "Severity": "HIGH",
        "Title": ..., "Description": ..., "PkgName": ..., "InstalledVersion": ...,
        "CVSS": {"nvd": {"V3Score": 8.8}}}]}]}
"""
from __future__ import annotations

from ..schemas import FindingCreate
from .base import SEVERITY_TO_CVSS, IngestAdapter, register

# Preferred CVSS source order when several vendors report a score.
_VENDOR_ORDER = ("nvd", "redhat", "ghsa", "bitnami")


def _cvss_from(cvss_map: dict) -> float | None:
    if not isinstance(cvss_map, dict):
        return None
    for vendor in _VENDOR_ORDER:
        entry = cvss_map.get(vendor) or {}
        if entry.get("V3Score") is not None:
            return float(entry["V3Score"])
    # Fall back to any vendor's V3Score, then any V2Score.
    for entry in cvss_map.values():
        if isinstance(entry, dict) and entry.get("V3Score") is not None:
            return float(entry["V3Score"])
    for entry in cvss_map.values():
        if isinstance(entry, dict) and entry.get("V2Score") is not None:
            return float(entry["V2Score"])
    return None


class TrivyAdapter(IngestAdapter):
    name = "trivy"

    def parse(self, data: dict | list) -> list[FindingCreate]:
        if not isinstance(data, dict):
            raise ValueError("Trivy input must be a JSON object")
        artifact = data.get("ArtifactName") or data.get("artifactName")

        findings: list[FindingCreate] = []
        for result in data.get("Results", []) or []:
            target = result.get("Target") or artifact
            for v in result.get("Vulnerabilities", []) or []:
                cve = v.get("VulnerabilityID")
                severity = str(v.get("Severity", "unknown")).lower()
                cvss = _cvss_from(v.get("CVSS") or {})
                if cvss is None:
                    cvss = SEVERITY_TO_CVSS.get(severity, 0.0)

                pkg = v.get("PkgName")
                version = v.get("InstalledVersion")
                title = v.get("Title") or f"{pkg or 'package'}: {cve or 'vulnerability'}"

                findings.append(
                    FindingCreate(
                        title=title[:500],
                        description=v.get("Description"),
                        source_tool="trivy",
                        asset_identifier=target,
                        cve=cve.upper() if cve else None,
                        cvss_base=cvss,
                        evidence=f"{pkg} {version}".strip() if pkg else None,
                        raw=v,
                    )
                )
        return findings


register(TrivyAdapter())
