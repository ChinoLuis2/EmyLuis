"""Ingestion adapter interface.

An adapter turns one tool's native output into a list of normalized
`FindingCreate` objects. Per-tool adapters (for the offensive forks that scan a
lab) subclass this and register themselves in ADAPTERS.
"""
from __future__ import annotations

import abc

from ..schemas import FindingCreate

# Fallback mapping from a qualitative severity label to an approximate CVSS base
# score, used when a tool reports a severity word but no numeric score.
SEVERITY_TO_CVSS = {
    "critical": 9.5,
    "high": 8.0,
    "medium": 5.5,
    "moderate": 5.5,
    "low": 3.0,
    "info": 0.0,
    "informational": 0.0,
    "none": 0.0,
    "unknown": 0.0,
}


class IngestAdapter(abc.ABC):
    #: short name used in the API path, e.g. /api/ingest/sarif
    name: str = ""

    @abc.abstractmethod
    def parse(self, data: dict | list) -> list[FindingCreate]:
        ...


# Registry, populated by the concrete adapters below.
ADAPTERS: dict[str, IngestAdapter] = {}


def register(adapter: IngestAdapter) -> IngestAdapter:
    ADAPTERS[adapter.name] = adapter
    return adapter
