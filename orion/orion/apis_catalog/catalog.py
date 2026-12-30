"""Query interface over the distilled public-apis catalogue.

Loads the shipped ``data/apis_catalog.json`` index (built by :mod:`.parser`)
and exposes simple, dependency-free lookups so the assistant can discover a
free external API by category and authentication type at runtime.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Iterable

_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "apis_catalog.json"


@lru_cache(maxsize=1)
def _load() -> dict:
    if not _DATA_PATH.exists():
        raise FileNotFoundError(
            f"API catalogue index not found at {_DATA_PATH}. "
            "Build it with: python -m orion.integrations.apis_catalog.cli build <README.md>"
        )
    return json.loads(_DATA_PATH.read_text(encoding="utf-8"))


def categories() -> list[str]:
    """All known API categories."""
    return list(_load()["categories"])


def auth_types() -> list[str]:
    """All distinct authentication types in the catalogue."""
    return list(_load()["auth_types"])


def _matches(entry: dict, *, category: str | None, auth: str | None,
             https_only: bool, keyword: str | None) -> bool:
    if category and entry["category"].lower() != category.lower():
        return False
    if auth and entry["auth"].lower() != auth.lower():
        return False
    if https_only and not entry["https"]:
        return False
    if keyword:
        kw = keyword.lower()
        hay = f"{entry['name']} {entry['description']} {entry['category']}".lower()
        if kw not in hay:
            return False
    return True


def search(
    *,
    category: str | None = None,
    auth: str | None = None,
    keyword: str | None = None,
    https_only: bool = False,
    limit: int | None = 50,
) -> list[dict]:
    """Return catalogue entries matching every supplied filter.

    Args:
        category: exact category name, e.g. ``"Weather"`` (case-insensitive).
        auth: authentication type, e.g. ``"No Auth"`` or ``"apiKey"``.
        keyword: substring matched against name/description/category.
        https_only: keep only APIs served over HTTPS.
        limit: maximum results (``None`` for all).
    """
    out: list[dict] = []
    for entry in _load()["entries"]:
        if _matches(entry, category=category, auth=auth,
                    https_only=https_only, keyword=keyword):
            out.append(entry)
            if limit is not None and len(out) >= limit:
                break
    return out


def no_auth(category: str | None = None, keyword: str | None = None,
            limit: int | None = 50) -> list[dict]:
    """Convenience: APIs that need no authentication (``auth == "No Auth"``)."""
    return search(category=category, auth="No Auth", keyword=keyword,
                  https_only=True, limit=limit)


def stats() -> dict:
    data = _load()
    by_auth: dict[str, int] = {}
    for e in data["entries"]:
        by_auth[e["auth"]] = by_auth.get(e["auth"], 0) + 1
    return {
        "total": data["count"],
        "categories": len(data["categories"]),
        "by_auth": dict(sorted(by_auth.items(), key=lambda kv: -kv[1])),
        "source": data["source"],
    }


def format_entries(entries: Iterable[dict]) -> str:
    lines = []
    for e in entries:
        tls = "https" if e["https"] else "http"
        lines.append(f"- {e['name']} [{e['category']}] auth={e['auth']} {tls}\n"
                     f"    {e['description']}\n    {e['url']}")
    return "\n".join(lines) if lines else "(no matches)"
