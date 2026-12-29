"""Generic VulnPrio JSON ingestion.

The simplest input shape — a JSON list (or {"findings": [...]}) of objects whose
keys map directly onto `FindingCreate`. This is the normalized format the
per-tool adapters will eventually target, and a convenient manual-import path.

Example::

    [
      {"title": "SQLi in /login", "cve": "CVE-2021-1234", "cvss_base": 9.1,
       "asset_identifier": "https://lab.local/login", "source_tool": "manual"}
    ]
"""
from __future__ import annotations

from ..schemas import FindingCreate
from .base import IngestAdapter, register

_ALLOWED = set(FindingCreate.model_fields.keys())


class GenericAdapter(IngestAdapter):
    name = "generic"

    def parse(self, data: dict | list) -> list[FindingCreate]:
        if isinstance(data, dict):
            data = data.get("findings", [])
        if not isinstance(data, list):
            raise ValueError("Generic input must be a JSON list or {'findings': [...]}")

        findings: list[FindingCreate] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            # Keep unknown keys in raw for traceability.
            known = {k: v for k, v in item.items() if k in _ALLOWED}
            extra = {k: v for k, v in item.items() if k not in _ALLOWED}
            if extra:
                raw = dict(known.get("raw") or {})
                raw.update(extra)
                known["raw"] = raw
            findings.append(FindingCreate(**known))
        return findings


register(GenericAdapter())
