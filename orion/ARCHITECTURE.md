# Orion — Architecture

Orion is an **orchestrator**, not a merge of the other projects. The cloned repos
stay where they are; Orion references and bridges to the benign ones.

```
                         ┌──────────────┐
      request  ─────────▶│ Orchestrator │  rank candidates by learned success,
                         │   (brain)    │  run resilient, fail over, record
                         └──────┬───────┘
             ┌──────────────────┼───────────────────┐
             ▼                  ▼                    ▼
        Registry          Resilience            Outcome log
     (capabilities)   (retry/breaker/timeout)  (learning data)
             │                                       │
   ┌─────────┴─────────┐                   ┌─────────┴─────────┐
   ▼         ▼         ▼                   ▼                   ▼
 built-in  built-in  external adapters  Diagnostics        Repair
 (apis/    (memory/  (browser-use, …)   (recurring         (auto-heal policy;
  knowledge)          [optional]         failures)          proposals for humans)
```

## Modules

- `core/capability.py` — the uniform `Capability` (name, intents, handler, `sensitive`).
- `core/registry.py` — holds capabilities; finds candidates for an intent.
- `core/resilience.py` — `run_resilient`: retries + `CircuitBreaker` + timeout.
- `core/policy.py` — `policy.json` Orion may adjust about itself (reversible).
- `core/orchestrator.py` — ranks, runs, fails over, records; enforces confirmation.
- `learning/outcomes.py` — append-only log + per-capability stats and ranking score.
- `learning/diagnostics.py` — turns failures into findings + recommendations.
- `learning/repair.py` — bounded self-heal + human-reviewable proposals.
- `capabilities/builtin.py` — API discovery, memory, knowledge (bundled, no deps).
- `capabilities/external.py` — optional adapters; register only when importable.
- `app.py` — `build_orion()` factory and `maintain()` self-care pass.
- `cli.py` — the single command-line entry point.

## The learning loop

1. Orchestrator picks candidates for an intent and ranks them by
   `OutcomeStore.ranking_score` (success rate minus a small latency penalty;
   an optimistic prior for under-tested capabilities so new ones get explored).
2. It runs the top candidate through `run_resilient`; on failure it fails over
   to the next.
3. Each attempt is appended to `outcomes.jsonl`.
4. `maintain()` reads that log, diagnoses recurring failures, self-heals what is
   safe, and writes proposals for the rest.

Result: routing improves with use, transient faults are absorbed, and persistent
faults are contained — without retraining or self-modifying code.

## Safety model (the deliberate ceiling)

- **Benign scope.** Orion orchestrates general-purpose capabilities. Autonomous
  offensive-security frameworks are **not** bundled or wired into its loop.
- **Human in the loop.** Capabilities marked `sensitive` (e.g. web automation)
  never run without explicit confirmation.
- **Bounded self-repair.** Self-healing may only make reversible, config-level
  changes inside `$ORION_HOME` (such as disabling a flapping capability). It
  cannot edit code, install software, reach the network, or touch anything
  outside its home directory. Everything deeper becomes a written proposal a
  human reviews and applies.
- **Auditable.** Every decision leaves a trace: `outcomes.jsonl`,
  `self_heal.log.jsonl`, and the `proposals/` directory.

## Self-evolution

`orion/self_evolution/` is a decoupled module for bounded recursive
self-improvement. The flow for a code change:

```
   candidate diff
        │
        ▼
 create_restore_point (git tag)
        │
        ▼
 validate_patch ── throwaway git worktree ── apply + run tests   (live tree untouched)
        │ ok
        ▼
 frozen evaluators ── protected tests Orion may not edit ── must pass
        │ ok
        ▼
 propose_patch ──▶ proposals/patches/*.diff + rationale
        │
        ▼
   ╔═══════════════════ HUMAN REVIEWS & APPLIES ═══════════════════╗
   ║ Orion never commits, merges or pushes. apply_locally needs     ║
   ║ confirm=True and still only touches the working tree.          ║
   ╚════════════════════════════════════════════════════════════════╝
```

Skills follow the same shape: `propose` (syntax + sandbox self-test) → proposal
→ `approve` (human) → `load_approved` activates it as a capability.

**Hard rails** (`rsi_controller`): frozen evaluators gate every proposal and are
integrity-checked; `max_rsi_iterations` caps the loop; only reversible config
changes self-heal. The spec's `ENABLE_SELF_MODIFICATION` / `AUTO_APPLY_IMPROVEMENTS`
are deliberately **not** honoured for code — the human is the merge gate by design.

## Extending

Add a capability:

```python
from orion.core.capability import Capability
orch.register(Capability(
    name="translate", description="translate text",
    intents=("translate", "idioma"), handler=my_translate_fn))
```

Bridge an external project: add an `ExternalAdapter` in `capabilities/external.py`
with an import probe; it lights up when that project is installed.
