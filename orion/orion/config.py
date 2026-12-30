"""Runtime configuration for Orion.

All state lives under a single home directory (``$ORION_HOME`` or ``~/.orion``)
so Orion is self-contained and easy to back up or wipe. Values come from the
environment with safe defaults; nothing here reaches the network.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _home() -> Path:
    return Path(os.environ.get("ORION_HOME") or (Path.home() / ".orion"))


@dataclass(frozen=True)
class Settings:
    home: Path = field(default_factory=_home)

    # Resilience defaults
    max_attempts: int = 3
    backoff_base: float = 0.2          # seconds, exponential
    breaker_threshold: int = 5         # consecutive failures before opening
    breaker_cooldown: float = 30.0     # seconds before half-open
    call_timeout: float = 30.0         # seconds per capability call

    # Learning
    min_samples_for_ranking: int = 3   # before trusting a success-rate

    @property
    def outcomes_path(self) -> Path:
        return self.home / "outcomes.jsonl"

    @property
    def memory_dir(self) -> Path:
        return self.home / "memory"

    @property
    def knowledge_corpus(self) -> Path:
        return self.home / "knowledge" / "corpus.jsonl"

    @property
    def proposals_dir(self) -> Path:
        return self.home / "proposals"

    @property
    def policy_path(self) -> Path:
        # Runtime policy Orion may adjust itself (e.g. disable a flapping capability).
        return self.home / "policy.json"

    def ensure_dirs(self) -> "Settings":
        for p in (self.home, self.memory_dir, self.proposals_dir,
                  self.knowledge_corpus.parent):
            p.mkdir(parents=True, exist_ok=True)
        return self


def load_settings() -> Settings:
    return Settings().ensure_dirs()
