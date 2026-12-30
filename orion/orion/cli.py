"""Orion command line — a single entry point to the whole assistant.

    orion capabilities                 list what Orion can do right now
    orion ask "<intent>" [--k v ...]   route a request to the best capability
    orion doctor                       diagnose health from the outcome log
    orion maintain                     diagnose + self-heal + write proposals
    orion stats                        show learned per-capability statistics
"""

from __future__ import annotations

import argparse
import json

from .app import build_orion, maintain
from .core.orchestrator import Request


def _kv(pairs: list[str]) -> dict:
    out: dict = {}
    for p in pairs or []:
        if "=" not in p:
            continue
        k, v = p.split("=", 1)
        if v.isdigit():
            v = int(v)
        elif v.lower() in ("true", "false"):
            v = v.lower() == "true"
        out[k] = v
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="orion", description="Unified self-improving assistant")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("capabilities", help="list available capabilities")

    a = sub.add_parser("ask", help="route a request")
    a.add_argument("intent")
    a.add_argument("--param", "-p", action="append", default=[], help="key=value (repeatable)")
    a.add_argument("--capability", help="pin to a specific capability")
    a.add_argument("--confirm", action="store_true", help="confirm a sensitive capability")

    sub.add_parser("doctor", help="diagnose health")
    sub.add_parser("maintain", help="diagnose, self-heal and write proposals")
    sub.add_parser("stats", help="show learned statistics")

    ev = sub.add_parser("evolve", help="bounded, human-gated self-evolution")
    ev.add_argument("action", choices=["safety", "reflect", "skills", "approve", "reject"])
    ev.add_argument("name", nargs="?", help="skill name (for approve/reject)")
    ev.add_argument("--repo", help="git repo root for code evolution")

    args = ap.parse_args(argv)
    orch = build_orion()

    if args.cmd == "capabilities":
        for c in orch.registry.available():
            flag = " [sensitive]" if c.sensitive else ""
            print(f"- {c.name}{flag}: {c.description}")
    elif args.cmd == "ask":
        res = orch.handle(Request(intent=args.intent, params=_kv(args.param),
                                  capability=args.capability, confirm=args.confirm))
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2, default=str))
        return 0 if res.ok else 1
    elif args.cmd == "doctor":
        from .learning.diagnostics import diagnose
        print(json.dumps(diagnose(orch.outcomes).to_dict(), ensure_ascii=False, indent=2))
    elif args.cmd == "maintain":
        print(json.dumps(maintain(orch).to_dict(), ensure_ascii=False, indent=2))
    elif args.cmd == "stats":
        stats = {k: {"total": s.total, "ok": s.ok,
                     "success_rate": round(s.success_rate, 3),
                     "avg_latency_ms": round(s.avg_latency_ms, 1)}
                 for k, s in orch.outcomes.stats().items()}
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    elif args.cmd == "evolve":
        from .app import build_controller
        ctrl = build_controller(orch, repo_root=args.repo)
        if args.action == "safety":
            print(json.dumps(ctrl.safety_report(), ensure_ascii=False, indent=2))
        elif args.action == "reflect":
            print(json.dumps(ctrl.reflect(), ensure_ascii=False, indent=2))
        elif args.action == "skills":
            print(json.dumps({"proposals": ctrl.skills.list_proposals(),
                              "approved": ctrl.skills.list_approved()},
                             ensure_ascii=False, indent=2))
        elif args.action == "approve":
            if not args.name:
                print("approve needs a skill name"); return 1
            print(f"approved -> {ctrl.skills.approve(args.name)}")
        elif args.action == "reject":
            if not args.name:
                print("reject needs a skill name"); return 1
            print(f"rejected: {ctrl.skills.reject(args.name)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
