"""Persistent semantic memory for Orion.

Modelled on OpenClaw's ``memory-core`` (AGPL-free MIT project): durable entries
with an *origin* and *kind*, an append-only log, relevance-ranked recall, and
first-class "standing intents" (persistent user rules). The default scorer is a
dependency-free lexical ranker; swap in an embedding backend (e.g. LanceDB, as
OpenClaw does) by passing a different ``scorer`` to :class:`MemoryStore`.

Storage format: one JSON object per line (JSONL) at ``entries.jsonl`` plus a
``tombstones`` set for forgotten ids, so history is append-only and auditable.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable, Iterable

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Kinds that represent durable user rules the assistant should always honour.
INTENT_KIND = "intent"


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@dataclass
class MemoryEntry:
    id: str
    text: str
    kind: str = "note"
    origin: str = "assistant"
    tags: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    score: float | None = None  # populated by recall(), not persisted

    def to_dict(self, *, with_score: bool = True) -> dict:
        d = asdict(self)
        if not with_score:
            d.pop("score", None)
        elif self.score is None:
            d.pop("score", None)
        return d

    def persisted(self) -> dict:
        return {k: v for k, v in asdict(self).items() if k != "score"}


Scorer = Callable[[list[str], "MemoryEntry"], float]


def lexical_scorer(corpus: list[MemoryEntry]) -> Scorer:
    """Build an idf-weighted lexical scorer over the current corpus.

    Rare query terms count more, mirroring how OpenClaw biases recall toward
    distinctive content rather than stop-words.
    """
    df: dict[str, int] = {}
    for e in corpus:
        for tok in set(_tokens(e.text) + e.tags):
            df[tok] = df.get(tok, 0) + 1
    n = max(len(corpus), 1)
    idf = {t: math.log(1 + n / (1 + c)) for t, c in df.items()}

    def score(query_tokens: list[str], entry: MemoryEntry) -> float:
        hay = set(_tokens(entry.text) + [t.lower() for t in entry.tags])
        if not hay:
            return 0.0
        hit = sum(idf.get(t, 0.3) for t in set(query_tokens) if t in hay)
        # Length-normalise so short, on-point notes are not drowned out.
        return hit / math.sqrt(len(hay))

    return score


class MemoryStore:
    def __init__(self, directory: str | Path, scorer: Callable[[list[MemoryEntry]], Scorer] | None = None):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "entries.jsonl"
        self.tombstone_path = self.dir / "tombstones.json"
        self._scorer_factory = scorer or lexical_scorer

    # ------------------------------------------------------------------ #
    @classmethod
    def default(cls) -> "MemoryStore":
        base = os.environ.get("ORION_MEMORY_DIR") or (Path.home() / ".orion" / "memory")
        return cls(base)

    # ------------------------------------------------------------------ #
    def _tombstones(self) -> set[str]:
        if self.tombstone_path.exists():
            return set(json.loads(self.tombstone_path.read_text(encoding="utf-8")))
        return set()

    def _all(self) -> list[MemoryEntry]:
        if not self.path.exists():
            return []
        dead = self._tombstones()
        out: list[MemoryEntry] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            raw = json.loads(line)
            if raw.get("id") in dead:
                continue
            raw.pop("score", None)
            out.append(MemoryEntry(**raw))
        # Last write wins for a given id (updates are appends).
        by_id: dict[str, MemoryEntry] = {}
        for e in out:
            by_id[e.id] = e
        return list(by_id.values())

    # ------------------------------------------------------------------ #
    def remember(self, text: str, *, kind: str = "note", origin: str = "assistant",
                 tags: Iterable[str] | None = None) -> MemoryEntry:
        """Append a durable memory and return it."""
        entry = MemoryEntry(
            id=uuid.uuid4().hex[:12],
            text=text.strip(),
            kind=kind,
            origin=origin,
            tags=[t.strip() for t in (tags or []) if t.strip()],
        )
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry.persisted(), ensure_ascii=False) + "\n")
        return entry

    def recall(self, query: str, *, limit: int = 5, kind: str | None = None) -> list[MemoryEntry]:
        """Return the most relevant non-forgotten memories for ``query``."""
        corpus = [e for e in self._all() if kind is None or e.kind == kind]
        if not corpus:
            return []
        score = self._scorer_factory(corpus)
        q = _tokens(query)
        ranked = []
        for e in corpus:
            s = score(q, e)
            if s > 0:
                e.score = round(s, 4)
                ranked.append(e)
        ranked.sort(key=lambda e: e.score or 0, reverse=True)
        return ranked[:limit]

    def intents(self) -> list[MemoryEntry]:
        """All standing intents (persistent user rules), newest first."""
        items = [e for e in self._all() if e.kind == INTENT_KIND]
        items.sort(key=lambda e: e.created_at, reverse=True)
        return items

    def forget(self, entry_id: str) -> bool:
        """Tombstone an entry id. Returns True if it existed."""
        existing = {e.id for e in self._all()}
        if entry_id not in existing:
            return False
        dead = self._tombstones()
        dead.add(entry_id)
        self.tombstone_path.write_text(json.dumps(sorted(dead)), encoding="utf-8")
        return True

    def all(self) -> list[MemoryEntry]:
        return self._all()
