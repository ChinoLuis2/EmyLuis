"""Clean and chunk Markdown reference docs into a RAG-ready corpus.

Takes curated open-source docs (awesome lists, freeCodeCamp, developer-roadmap,
free-programming-books, coding-interview-university, ...) and produces a JSONL
corpus of clean text chunks with provenance metadata, ready to embed into
Orion's semantic memory. We never copy the source files into the package;
this is a build step that reads an external checkout and writes a corpus.

Design goals: deterministic ids (dedupe across runs), no third-party deps,
and conservative cleaning that keeps technical prose while dropping badges,
raw HTML, nav tables and boilerplate.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, asdict
from fnmatch import fnmatch
from pathlib import Path
from typing import Iterable, Iterator

# --- cleaning -------------------------------------------------------------- #
_FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_BADGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")          # ![alt](img)
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")           # [text](url) -> text
_CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
_MULTI_BLANK_RE = re.compile(r"\n{3,}")
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")


def clean_markdown(text: str, *, drop_code: bool = True) -> str:
    """Return human-readable prose from Markdown.

    Strips YAML frontmatter, HTML, images/badges, and (optionally) fenced code,
    and flattens links to their anchor text. Table separators are removed.
    """
    text = _FRONTMATTER_RE.sub("", text)
    if drop_code:
        text = _CODE_FENCE_RE.sub(" ", text)
    text = _BADGE_RE.sub("", text)
    text = _HTML_TAG_RE.sub("", text)
    text = _LINK_RE.sub(r"\1", text)
    lines = [ln for ln in text.splitlines() if not _TABLE_SEP_RE.match(ln)]
    text = "\n".join(lines)
    return _MULTI_BLANK_RE.sub("\n\n", text).strip()


# --- chunking -------------------------------------------------------------- #
@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    repo: str
    path: str
    title: str
    heading: str

    def to_dict(self) -> dict:
        return asdict(self)


def _split_by_heading(text: str) -> Iterator[tuple[str, str]]:
    """Yield (heading, body) sections split at Markdown headings."""
    heading = ""
    buf: list[str] = []
    for line in text.splitlines():
        m = _HEADING_RE.match(line)
        if m:
            if buf:
                yield heading, "\n".join(buf).strip()
                buf = []
            heading = m.group(2).strip()
        else:
            buf.append(line)
    if buf:
        yield heading, "\n".join(buf).strip()


def _pack(body: str, max_chars: int) -> Iterator[str]:
    """Pack paragraphs into chunks no larger than ``max_chars``."""
    cur = ""
    for para in re.split(r"\n\s*\n", body):
        para = para.strip()
        if not para:
            continue
        if cur and len(cur) + len(para) + 2 > max_chars:
            yield cur
            cur = para
        else:
            cur = f"{cur}\n\n{para}" if cur else para
    if cur:
        yield cur


def chunk_document(text: str, *, repo: str, path: str, title: str,
                   max_chars: int = 1200, min_chars: int = 80) -> Iterator[Chunk]:
    cleaned = clean_markdown(text)
    for heading, body in _split_by_heading(cleaned):
        for piece in _pack(body, max_chars):
            if len(piece) < min_chars:
                continue
            digest = hashlib.sha256(f"{repo}|{path}|{heading}|{piece}".encode()).hexdigest()[:16]
            yield Chunk(id=digest, text=piece, repo=repo, path=path,
                        title=title, heading=heading)


# --- source walking -------------------------------------------------------- #
@dataclass
class Source:
    repo: str                       # logical name, e.g. "awesome"
    root: str                       # path to the checkout
    include: tuple[str, ...] = ("**/*.md",)
    exclude: tuple[str, ...] = ()
    max_files: int | None = None


def _excluded(rel: str, name: str, patterns: tuple[str, ...]) -> bool:
    """True if ``rel`` (posix path) or its basename matches any exclude glob.

    ``fnmatch`` is not path-aware (``*`` spans ``/``), which is what we want for
    simple ``dir/**`` and ``README-*.md`` style excludes; a ``**/`` prefix is
    also honoured against the basename.
    """
    for ex in patterns:
        base = ex[3:] if ex.startswith("**/") else ex
        if fnmatch(rel, ex) or fnmatch(name, base) or fnmatch(rel, base):
            return True
    return False


def _iter_files(src: Source) -> Iterator[Path]:
    root = Path(src.root)
    seen: set[Path] = set()
    count = 0
    for pattern in src.include:
        for p in sorted(root.glob(pattern)):
            if p in seen or not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            if _excluded(rel, p.name, src.exclude):
                continue
            seen.add(p)
            yield p
            count += 1
            if src.max_files and count >= src.max_files:
                return


def ingest(sources: Iterable[Source], out_path: str | Path,
           *, max_chars: int = 1200) -> dict:
    """Ingest all ``sources`` into a JSONL corpus at ``out_path``.

    Returns a manifest: files/chunks per repo. Ids are stable, so re-running
    over the same inputs yields the same corpus.
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict[str, int]] = {}
    seen_ids: set[str] = set()
    n_chunks = 0
    with out.open("w", encoding="utf-8") as fh:
        for src in sources:
            files = chunks = 0
            for fp in _iter_files(src):
                try:
                    raw = fp.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                title = fp.stem.replace("-", " ").replace("_", " ")
                rel = fp.relative_to(src.root).as_posix()
                files += 1
                for ch in chunk_document(raw, repo=src.repo, path=rel, title=title,
                                         max_chars=max_chars):
                    if ch.id in seen_ids:
                        continue
                    seen_ids.add(ch.id)
                    fh.write(json.dumps(ch.to_dict(), ensure_ascii=False) + "\n")
                    chunks += 1
                    n_chunks += 1
            manifest[src.repo] = {"files": files, "chunks": chunks}
    return {"out": str(out), "total_chunks": n_chunks, "repos": manifest}
