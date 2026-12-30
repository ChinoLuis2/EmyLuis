"""Outcome log and the statistics Orion learns from.

Every capability invocation is appended here. The orchestrator reads the
aggregated success rate and latency back to *rank* candidate capabilities, so
Orion routes toward what has actually worked — it gets smarter from use, with no
model training and no code changes. The log is append-only JSONL.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import Outcome


@dataclass
class CapStats:
    capability: str
    total: int = 0
    ok: int = 0
    latency_sum: float = 0.0

    @property
    def success_rate(self) -> float:
        return self.ok / self.total if self.total else 0.0

    @property
    def avg_latency_ms(self) -> float:
        return self.latency_sum / self.total if self.total else 0.0


class OutcomeStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, outcome: Outcome) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(outcome.to_dict(), ensure_ascii=False) + "\n")

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def stats(self) -> dict[str, CapStats]:
        agg: dict[str, CapStats] = {}
        for r in self._read():
            s = agg.setdefault(r["capability"], CapStats(r["capability"]))
            s.total += 1
            s.ok += 1 if r.get("ok") else 0
            s.latency_sum += float(r.get("latency_ms", 0.0))
        return agg

    def recent_failures(self, limit: int = 50) -> list[dict]:
        fails = [r for r in self._read() if not r.get("ok")]
        return fails[-limit:]

    def ranking_score(self, capability: str, *, min_samples: int) -> float:
        """A score in [0,1] used to order candidates. Unknown/undersampled
        capabilities get a neutral-optimistic prior so they are still tried."""
        s = self.stats().get(capability)
        if not s or s.total < min_samples:
            return 0.7  # optimistic prior: explore new/under-tested capabilities
        # Blend success rate with a mild latency penalty.
        latency_penalty = min(s.avg_latency_ms / 10_000.0, 0.2)
        return max(0.0, s.success_rate - latency_penalty)

    def failure_clusters(self) -> list[tuple[str, str, int]]:
        """Group recent failures by (capability, error_type), most frequent first."""
        counts: dict[tuple[str, str], int] = defaultdict(int)
        for r in self._read():
            if not r.get("ok"):
                counts[(r["capability"], r.get("error_type") or "Unknown")] += 1
        return sorted(((c, e, n) for (c, e), n in counts.items()),
                      key=lambda t: t[2], reverse=True)
