"""SARIF 2.1.0 ingestion.

SARIF is the OASIS standard emitted by many scanners (CodeQL, Semgrep, Trivy,
Nuclei via converters, ...). We map each `result` to a normalized finding and
pull severity/CVE from the rule metadata and result properties where present.
"""
from __future__ import annotations

import re

from ..schemas import FindingCreate
from .base import IngestAdapter, register

_CVE_RE = re.compile(r"CVE-\d{4}-\d{4,7}", re.IGNORECASE)

# SARIF result.level -> approximate CVSS base, when no numeric score is given.
_LEVEL_TO_CVSS = {"error": 8.0, "warning": 5.0, "note": 3.0, "none": 0.0}


def _first_cve(*texts: str | None) -> str | None:
    for t in texts:
        if t:
            m = _CVE_RE.search(t)
            if m:
                return m.group(0).upper()
    return None


def _location(result: dict) -> str | None:
    try:
        phys = result["locations"][0]["physicalLocation"]
        uri = phys.get("artifactLocation", {}).get("uri")
        region = phys.get("region", {})
        line = region.get("startLine")
        return f"{uri}:{line}" if line else uri
    except (KeyError, IndexError, TypeError):
        return None


class SarifAdapter(IngestAdapter):
    name = "sarif"

    def parse(self, data: dict | list) -> list[FindingCreate]:
        if not isinstance(data, dict):
            raise ValueError("SARIF document must be a JSON object")
        findings: list[FindingCreate] = []

        for run in data.get("runs", []):
            driver = run.get("tool", {}).get("driver", {})
            tool_name = driver.get("name", "sarif")

            # Index rules by id for metadata lookup.
            rules = {r.get("id"): r for r in driver.get("rules", []) if r.get("id")}

            for result in run.get("results", []):
                rule_id = result.get("ruleId")
                rule = rules.get(rule_id, {})
                message = (result.get("message") or {}).get("text") or rule_id or "Finding"

                # CVSS: prefer an explicit numeric score in properties, else map level.
                props = {**rule.get("properties", {}), **result.get("properties", {})}
                cvss = None
                for key in ("cvssScore", "cvss_base", "security-severity", "security_severity"):
                    if key in props:
                        try:
                            cvss = float(props[key])
                            break
                        except (TypeError, ValueError):
                            pass
                if cvss is None:
                    cvss = _LEVEL_TO_CVSS.get(result.get("level", "warning"), 5.0)

                tags = rule.get("properties", {}).get("tags", []) or []
                cve = _first_cve(rule_id, message, " ".join(map(str, tags)),
                                 rule.get("fullDescription", {}).get("text"))

                findings.append(
                    FindingCreate(
                        title=(rule.get("shortDescription", {}).get("text") or message)[:500],
                        description=(rule.get("fullDescription", {}).get("text") or message),
                        source_tool=tool_name,
                        asset_identifier=_location(result),
                        cve=cve,
                        cvss_base=cvss,
                        evidence=_location(result),
                        raw=result,
                    )
                )
        return findings


register(SarifAdapter())
