"""Build and query a RAG corpus from curated Markdown reference repos.

    python -m orion.integrations.knowledge.cli build \
        --root /path/to/external_refs --out ~/.orion/knowledge/corpus.jsonl
    python -m orion.integrations.knowledge.cli search "sql vs nosql" --limit 5
    python -m orion.integrations.knowledge.cli stats

The ``--root`` directory is expected to contain checkouts named like the
public repos (awesome, freeCodeCamp, developer-roadmap, ...). Missing repos are
skipped. ``--max-files`` caps files per repo for a quick first pass.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .base import KnowledgeBase, format_hits
from .ingest import Source, ingest

# repo folder name -> include globs (keep the content-bearing Markdown, skip chrome)
_DEFAULT_SOURCES = {
    "awesome": {"include": ("readme.md", "README.md")},
    "free-programming-books": {"include": ("books/**/*.md", "*.md")},
    "coding-interview-university": {"include": ("README.md", "**/*.md")},
    "developer-roadmap": {"include": ("roadmaps/**/content/**/*.md",)},
    "freeCodeCamp": {"include": ("curriculum/**/*.md", "docs/**/*.md")},
    "system-design-primer": {"include": ("README.md", "**/*.md")},
    "build-your-own-x": {"include": ("README.md",)},
}


def _build_sources(root: Path, max_files: int | None) -> list[Source]:
    sources: list[Source] = []
    for name, cfg in _DEFAULT_SOURCES.items():
        checkout = root / name
        if not checkout.exists():
            continue
        sources.append(Source(
            repo=name,
            root=str(checkout),
            include=tuple(cfg["include"]),
            # Drop translated READMEs (README-ja.md, README-zh-Hans.md, ...) which
            # duplicate the English README; keep per-language *content* files.
            exclude=("node_modules/**", ".github/**", "**/CHANGELOG*.md",
                     "**/README-*.md", "**/README.*.md"),
            max_files=max_files,
        ))
    return sources


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="knowledge")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="build the corpus from cloned reference repos")
    b.add_argument("--root", required=True, help="directory holding the cloned reference repos")
    b.add_argument("--out", required=True, help="path to write the JSONL corpus")
    b.add_argument("--max-files", type=int, default=None, help="cap files per repo (quick pass)")
    b.add_argument("--max-chars", type=int, default=1200, help="max chars per chunk")

    s = sub.add_parser("search", help="search a built corpus")
    s.add_argument("query")
    s.add_argument("--corpus", help="corpus path (default: $ORION_KNOWLEDGE_DIR/corpus.jsonl)")
    s.add_argument("--repo", help="restrict to one source repo")
    s.add_argument("--limit", type=int, default=5)
    s.add_argument("--json", action="store_true")

    st = sub.add_parser("stats", help="show corpus statistics")
    st.add_argument("--corpus")

    args = ap.parse_args(argv)

    if args.cmd == "build":
        sources = _build_sources(Path(args.root), args.max_files)
        if not sources:
            print(f"No known reference repos found under {args.root}")
            return 1
        manifest = ingest(sources, args.out, max_chars=args.max_chars)
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    elif args.cmd == "search":
        kb = KnowledgeBase(args.corpus)
        hits = kb.search(args.query, limit=args.limit, repo=args.repo)
        print(json.dumps(hits, ensure_ascii=False, indent=2) if args.json else format_hits(hits))
    elif args.cmd == "stats":
        print(json.dumps(KnowledgeBase(args.corpus).stats(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
