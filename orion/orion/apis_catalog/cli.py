"""Command line for the API catalogue.

    python -m orion.integrations.apis_catalog.cli build <README.md> [out.json]
    python -m orion.integrations.apis_catalog.cli stats
    python -m orion.integrations.apis_catalog.cli categories
    python -m orion.integrations.apis_catalog.cli search --category Weather --auth "No Auth"
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import catalog, parser


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="apis_catalog")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="(re)build the catalogue index from a README")
    b.add_argument("readme")
    b.add_argument("out", nargs="?",
                   default=str(Path(__file__).resolve().parent.parent / "data" / "apis_catalog.json"))

    sub.add_parser("stats", help="show catalogue statistics")
    sub.add_parser("categories", help="list categories")

    s = sub.add_parser("search", help="search the catalogue")
    s.add_argument("--category")
    s.add_argument("--auth")
    s.add_argument("--keyword")
    s.add_argument("--https-only", action="store_true")
    s.add_argument("--limit", type=int, default=25)
    s.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)

    if args.cmd == "build":
        idx = parser.write_index(args.readme, args.out)
        print(f"Parsed {idx['count']} APIs across {len(idx['categories'])} categories -> {args.out}")
    elif args.cmd == "stats":
        print(json.dumps(catalog.stats(), ensure_ascii=False, indent=2))
    elif args.cmd == "categories":
        print("\n".join(catalog.categories()))
    elif args.cmd == "search":
        res = catalog.search(category=args.category, auth=args.auth,
                             keyword=args.keyword, https_only=args.https_only,
                             limit=args.limit)
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.json
              else catalog.format_entries(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
