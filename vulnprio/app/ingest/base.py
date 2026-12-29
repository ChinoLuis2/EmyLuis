"""Ingestion adapter interface.

An adapter turns one tool's native output into a list of normalized
`FindingCreate` objects. Per-tool adapters (for the offensive forks that scan a
lab) subclass this and register themselves in ADAPTERS.
"""
from __future__ import annotations

import abc

from ..schemas import FindingCreate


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
