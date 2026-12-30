"""Parse the public-apis catalogue (a Markdown file) into structured records.

Source of the data: https://github.com/public-apis/public-apis (MIT-licensed).
This module reads that project's ``README.md`` and distils it into a compact
JSON index that Orion can query offline. We ship only the distilled index,
never a copy of the upstream repository.

The upstream tables look like::

    ### Animals
    | API | Description | Auth | HTTPS | CORS |
    |---|---|---|---|---|
    | [Cat Facts](https://.../) | Daily cat facts | No | Yes | No |

Only tables whose header is exactly ``API | Description | Auth | HTTPS | CORS``
are parsed; promotional 3-column tables are ignored.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterator

# A 5-column catalogue header (cells, lower-cased, stripped).
_CATALOG_HEADER = ("api", "description", "auth", "https", "cors")

_HEADING_RE = re.compile(r"^#{2,4}\s+(.*\S)\s*$")
_ROW_RE = re.compile(r"^\|(.+)\|\s*$")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


@dataclass(frozen=True)
class ApiEntry:
    name: str
    url: str
    description: str
    auth: str          # normalised: "No Auth", "apiKey", "OAuth", "X-Mashape-Key", ...
    auth_raw: str      # exactly as written upstream (minus backticks)
    https: bool
    cors: str          # "Yes" | "No" | "Unknown"
    category: str

    def to_dict(self) -> dict:
        return asdict(self)


def _split_row(line: str) -> list[str]:
    """Split a Markdown table row into trimmed cell strings."""
    inner = _ROW_RE.match(line)
    raw = inner.group(1) if inner else line.strip().strip("|")
    return [c.strip() for c in raw.split("|")]


def _is_header(cells: list[str]) -> bool:
    norm = tuple(c.lower() for c in cells[:5])
    return norm == _CATALOG_HEADER


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(set(c) <= set("-: ") and c for c in cells)


def _normalise_auth(raw: str) -> str:
    val = raw.replace("`", "").strip()
    if val.lower() in ("no", "none", ""):
        return "No Auth"
    return val


def iter_entries(markdown: str) -> Iterator[ApiEntry]:
    """Yield one :class:`ApiEntry` per catalogue row found in ``markdown``."""
    category = "Uncategorised"
    in_table = False
    for line in markdown.splitlines():
        heading = _HEADING_RE.match(line)
        if heading:
            category = heading.group(1).strip()
            in_table = False
            continue

        # Upstream writes table *headers* without surrounding pipes
        # (``API | Description | Auth | HTTPS | CORS``) while data rows and the
        # separator keep them. Detect the header before the pipe gate.
        cells = _split_row(line)
        if _is_header(cells):
            in_table = True
            continue

        if not line.lstrip().startswith("|"):
            in_table = False
            continue
        if _is_separator(cells):
            continue
        if not in_table or len(cells) < 5:
            continue

        link = _LINK_RE.search(cells[0])
        if not link:
            continue
        name, url = link.group(1).strip(), link.group(2).strip()
        auth_raw = cells[2].replace("`", "").strip()
        yield ApiEntry(
            name=name,
            url=url,
            description=cells[1].strip(),
            auth=_normalise_auth(cells[2]),
            auth_raw=auth_raw or "No",
            https=cells[3].strip().lower() == "yes",
            cors=cells[4].strip() or "Unknown",
            category=category,
        )


def build_index(readme_path: str | Path) -> dict:
    """Parse ``readme_path`` and return a serialisable catalogue index."""
    text = Path(readme_path).read_text(encoding="utf-8")
    entries = [e.to_dict() for e in iter_entries(text)]
    categories = sorted({e["category"] for e in entries})
    auth_types = sorted({e["auth"] for e in entries})
    return {
        "source": "public-apis/public-apis (MIT)",
        "count": len(entries),
        "categories": categories,
        "auth_types": auth_types,
        "entries": entries,
    }


def write_index(readme_path: str | Path, out_path: str | Path) -> dict:
    index = build_index(readme_path)
    Path(out_path).write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return index


if __name__ == "__main__":  # pragma: no cover - manual build helper
    import argparse

    ap = argparse.ArgumentParser(description="Build the public-apis catalogue index.")
    ap.add_argument("readme", help="Path to public-apis README.md")
    ap.add_argument("out", help="Path to write catalog.json")
    args = ap.parse_args()
    idx = write_index(args.readme, args.out)
    print(f"Parsed {idx['count']} APIs across {len(idx['categories'])} categories -> {args.out}")
