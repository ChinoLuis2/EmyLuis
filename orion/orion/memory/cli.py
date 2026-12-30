"""Command line for persistent memory.

    python -m orion.integrations.memory.cli remember "text" --kind intent --tags a,b
    python -m orion.integrations.memory.cli recall "query" --limit 5
    python -m orion.integrations.memory.cli intents
    python -m orion.integrations.memory.cli forget <id>
"""

from __future__ import annotations

import argparse
import json

from .store import MemoryStore


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="memory")
    ap.add_argument("--dir", help="memory directory (default: $ORION_MEMORY_DIR or ~/.orion/memory)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("remember")
    r.add_argument("text")
    r.add_argument("--kind", default="note")
    r.add_argument("--tags", default="")
    r.add_argument("--origin", default="user")

    q = sub.add_parser("recall")
    q.add_argument("query")
    q.add_argument("--limit", type=int, default=5)
    q.add_argument("--kind")

    sub.add_parser("intents")

    f = sub.add_parser("forget")
    f.add_argument("id")

    args = ap.parse_args(argv)
    store = MemoryStore(args.dir) if args.dir else MemoryStore.default()

    if args.cmd == "remember":
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        e = store.remember(args.text, kind=args.kind, origin=args.origin, tags=tags)
        print(json.dumps(e.to_dict(), ensure_ascii=False, indent=2))
    elif args.cmd == "recall":
        res = store.recall(args.query, limit=args.limit, kind=args.kind)
        print(json.dumps([e.to_dict() for e in res], ensure_ascii=False, indent=2))
    elif args.cmd == "intents":
        print(json.dumps([e.to_dict() for e in store.intents()], ensure_ascii=False, indent=2))
    elif args.cmd == "forget":
        print("forgotten" if store.forget(args.id) else "not found")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
