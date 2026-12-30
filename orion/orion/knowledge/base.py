"""Query a built RAG corpus.

Loads a JSONL corpus produced by :mod:`.ingest` and ranks chunks against a
query with a dependency-free idf-weighted lexical scorer. Kept separate from
``integrations.memory`` on purpose: the knowledge corpus is large and
read-mostly (like OpenClaw's ``memory-corpus``), while personal memory stays
small and fast.

A real deployment can swap this for an embedding index; the public surface
(:meth:`KnowledgeBase.search`) stays the same.
"""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Iterable

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def default_corpus_path() -> Path:
    env = os.environ.get("ORION_KNOWLEDGE_DIR")
    base = Path(env) if env else (Path.home() / ".orion" / "knowledge")
    return base / "corpus.jsonl"


class KnowledgeBase:
    """In-memory index over a JSONL knowledge corpus."""

    def __init__(self, corpus_path: str | Path | None = None):
        self.path = Path(corpus_path) if corpus_path else default_corpus_path()
        self._chunks: list[dict] = []
        self._doc_tokens: list[set[str]] = []
        self._idf: dict[str, float] = {}
        self._loaded = False

    # ------------------------------------------------------------------ #
    @property
    def available(self) -> bool:
        return self.path.exists()

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        chunks: list[dict] = []
        doc_tokens: list[set[str]] = []
        df: dict[str, int] = {}
        if self.path.exists():
            with self.path.open(encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    ch = json.loads(line)
                    toks = set(_tokens(ch.get("text", "")) + _tokens(ch.get("heading", "")))
                    chunks.append(ch)
                    doc_tokens.append(toks)
                    for t in toks:
                        df[t] = df.get(t, 0) + 1
        n = max(len(chunks), 1)
        self._chunks = chunks
        self._doc_tokens = doc_tokens
        self._idf = {t: math.log(1 + n / (1 + c)) for t, c in df.items()}
        self._loaded = True

    # ------------------------------------------------------------------ #
    def search(self, query: str, *, limit: int = 5, repo: str | None = None) -> list[dict]:
        """Return the top ``limit`` chunks for ``query`` (optionally one repo)."""
        self._ensure_loaded()
        q = set(_tokens(query))
        if not q or not self._chunks:
            return []
        scored: list[tuple[float, dict]] = []
        for ch, toks in zip(self._chunks, self._doc_tokens):
            if repo and ch.get("repo") != repo:
                continue
            if not toks:
                continue
            hit = sum(self._idf.get(t, 0.3) for t in q if t in toks)
            if hit <= 0:
                continue
            score = hit / math.sqrt(len(toks))
            scored.append((round(score, 4), ch))
        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for score, ch in scored[:limit]:
            item = dict(ch)
            item["score"] = score
            out.append(item)
        return out

    def stats(self) -> dict:
        self._ensure_loaded()
        by_repo: dict[str, int] = {}
        for ch in self._chunks:
            r = ch.get("repo", "?")
            by_repo[r] = by_repo.get(r, 0) + 1
        return {
            "path": str(self.path),
            "available": self.available,
            "chunks": len(self._chunks),
            "by_repo": dict(sorted(by_repo.items(), key=lambda kv: -kv[1])),
        }


def format_hits(hits: Iterable[dict]) -> str:
    lines = []
    for h in hits:
        where = f"{h.get('repo')}/{h.get('path')}"
        head = h.get("heading") or h.get("title") or ""
        lines.append(f"- [{where}] {head}\n    {h['text'][:280].strip()}")
    return "\n".join(lines) if lines else "(no matches — is the corpus built?)"
