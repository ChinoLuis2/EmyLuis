# Orion 🛰️

**A unified, self-improving assistant orchestrator.**

Orion brings several capabilities together behind one entry point, routes each
request to the capability most likely to succeed, runs it resiliently, and
learns from every outcome so it keeps getting better. It diagnoses its own
recurring failures and heals what it safely can — while any change to its code
or to the outside world always passes through a human.

> Orion unifies **benign, general-purpose** capabilities. It deliberately does
> **not** bundle autonomous offensive-security tooling, and it is not an
> unsupervised autonomous actor. See [`ARCHITECTURE.md`](ARCHITECTURE.md) →
> *Safety model*.

## What it does today

| Capability | What it gives you | Source |
|---|---|---|
| `discover_apis` | find free external APIs by category / auth type | public-apis (MIT) |
| `remember` / `recall` | persistent memory with standing intents | OpenClaw memory-core (MIT) |
| `search_knowledge` | RAG search over curated technical docs | system-design-primer et al. |
| `web_automation` *(optional)* | browser tasks, if `browser-use` is installed | adapter |

New capabilities — including adapters to the other cloned projects — register
without touching the core.

## Install & run

```bash
cd orion
pip install -e .          # or: PYTHONPATH=. python -m orion.cli ...

orion capabilities                       # what Orion can do right now
orion ask "find me a weather api" -p category=Weather -p auth="No Auth"
orion ask "remember this" -p text="I ship on Fridays" -p kind=intent
orion ask "recall" -p query="when do I ship"
orion doctor                             # health from the outcome log
orion maintain                           # diagnose + self-heal + write proposals
orion stats                              # learned per-capability statistics
```

State lives under `$ORION_HOME` (default `~/.orion/`): `outcomes.jsonl` (what Orion
learns from), `memory/`, `policy.json` (what it may adjust about itself),
`proposals/` (fixes awaiting a human), `self_heal.log.jsonl`.

### Build the knowledge corpus (optional)

```bash
PYTHONPATH=. python -m orion.knowledge.cli build \
  --root /path/to/reference-repos --out ~/.orion/knowledge/corpus.jsonl
```

## How "self-improving" works (and its limits)

- **Self-correcting at runtime** — retries with backoff, per-capability circuit
  breakers, timeouts, and fail-over between capabilities.
- **Gets smarter from use** — every call is logged; the orchestrator ranks
  candidates by their real success rate and latency, so routing improves. No
  model training, no code changes.
- **Self-diagnosing & self-healing (bounded)** — `maintain` finds recurring
  failures and may take only *safe, reversible* actions (e.g. temporarily
  disabling a flapping capability in `policy.json`). Deeper fixes are written as
  **proposals** for a human to review and apply. Orion never edits its own code
  or acts outside its home directory on its own.

## Self-evolution (`orion/self_evolution/`) — human-gated

Five subsystems let Orion grow new skills and improve its code **without ever
merging on its own**:

| Subsystem | Autonomy |
|---|---|
| `sandbox` | isolated subprocess (CPU/mem limits, timeout) to validate generated code |
| `skill_library` | Actor proposes a skill → Verifier self-tests it in the sandbox → **proposal**; a human `approve`s it before it activates |
| `reflective_memory` | turns recurring errors into preventive rules in memory — fully autonomous (only writes notes) |
| `code_evolver` | `git` restore points + patch validation in a throwaway worktree + patch **proposals**; never commits/merges/pushes |
| `rsi_controller` | **frozen evaluators** gate every proposal, a hard iteration budget caps loops, and code merges stay human-gated |

```bash
orion evolve safety      # show the safety posture + remaining iteration budget
orion evolve reflect     # turn recent failures into preventive memory rules
orion evolve skills      # list skill proposals and approved skills
orion evolve approve <name>   # a human promotes a vetted skill
```

The spec flags `ENABLE_SELF_MODIFICATION` / `AUTO_APPLY_IMPROVEMENTS` are
**intentionally not honoured** for code: only reversible config changes
self-heal. See `ARCHITECTURE.md` → *Self-evolution*.

## Tests

```bash
cd orion && PYTHONPATH=. python -m pytest -q
```

## License

MIT (Orion' own code). Bundled/derived data keeps its upstream attribution; see
each module's docstring and `ARCHITECTURE.md`.
