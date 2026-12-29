"""Nuclei ingestion.

Nuclei (ProjectDiscovery) is a common recon/scan engine that the offensive forks
drive. Its JSON export (`nuclei -je out.json`) is an array of result objects:

    {"template-id": "...", "info": {"name": ..., "severity": "high",
      "description": ..., "classification": {"cve-id": ["CVE-..."],
      "cvss-score": 8.1}}, "host": "...", "matched-at": "..."}
"""
from __future__ import annotations

from ..schemas import FindingCreate
from .base import SEVERITY_TO_CVSS, IngestAdapter, register


def _first_cve(classification: dict) -> str | None:
    cve = classification.get("cve-id") or classification.get("cve_id")
    if isinstance(cve, list):
        return cve[0].upper() if cve else None
    if isinstance(cve, str) and cve:
        return cve.upper()
    return None


class NucleiAdapter(IngestAdapter):
    name = "nuclei"

    def parse(self, data: dict | list) -> list[FindingCreate]:
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise ValueError("Nuclei input must be a JSON array of results")

        findings: list[FindingCreate] = []
        for r in data:
            if not isinstance(r, dict):
                continue
            info = r.get("info", {}) or {}
            severity = str(info.get("severity", "info")).lower()
            classification = info.get("classification") or {}

            cvss = classification.get("cvss-score") or classification.get("cvss_score")
            try:
                cvss = float(cvss) if cvss is not None else SEVERITY_TO_CVSS.get(severity, 0.0)
            except (TypeError, ValueError):
                cvss = SEVERITY_TO_CVSS.get(severity, 0.0)

            host = r.get("host") or r.get("matched-at") or r.get("matched_at")
            matched = r.get("matched-at") or r.get("matched_at")

            findings.append(
                FindingCreate(
                    title=(info.get("name") or r.get("template-id") or "nuclei finding")[:500],
                    description=info.get("description"),
                    source_tool="nuclei",
                    asset_identifier=host,
                    cve=_first_cve(classification),
                    cvss_base=cvss,
                    cvss_vector=classification.get("cvss-metrics") or classification.get("cvss_metrics"),
                    evidence=matched,
                    raw=r,
                )
            )
        return findings


register(NucleiAdapter())
