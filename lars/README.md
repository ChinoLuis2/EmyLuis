# Lars 🛰️

**A unified, self-improving assistant orchestrator.**

Lars brings several capabilities together behind one entry point, routes each
request to the capability most likely to succeed, runs it resiliently, and
learns from every outcome so it keeps getting better. It diagnoses its own
recurring failures and heals what it safely can — while any change to its code
or to the outside world always passes through a human.

> Lars unifies **benign, general-purpose** capabilities. It deliberately does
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
cd lars
pip install -e .          # or: PYTHONPATH=. python -m lars.cli ...

lars capabilities                       # what Lars can do right now
lars ask "find me a weather api" -p category=Weather -p auth="No Auth"
lars ask "remember this" -p text="I ship on Fridays" -p kind=intent
lars ask "recall" -p query="when do I ship"
lars doctor                             # health from the outcome log
lars maintain                           # diagnose + self-heal + write proposals
lars stats                              # learned per-capability statistics
```

State lives under `$LARS_HOME` (default `~/.lars/`): `outcomes.jsonl` (what Lars
learns from), `memory/`, `policy.json` (what it may adjust about itself),
`proposals/` (fixes awaiting a human), `self_heal.log.jsonl`.

### Build the knowledge corpus (optional)

```bash
PYTHONPATH=. python -m lars.knowledge.cli build \
  --root /path/to/reference-repos --out ~/.lars/knowledge/corpus.jsonl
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
  **proposals** for a human to review and apply. Lars never edits its own code
  or acts outside its home directory on its own.

## Tests

```bash
cd lars && PYTHONPATH=. python -m pytest -q
```

## License

MIT (Lars' own code). Bundled/derived data keeps its upstream attribution; see
each module's docstring and `ARCHITECTURE.md`.
