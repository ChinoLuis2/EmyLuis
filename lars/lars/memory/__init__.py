"""Persistent semantic memory (modelled on OpenClaw's memory-core)."""

from .store import INTENT_KIND, MemoryEntry, MemoryStore, lexical_scorer

__all__ = ["MemoryStore", "MemoryEntry", "lexical_scorer", "INTENT_KIND"]
