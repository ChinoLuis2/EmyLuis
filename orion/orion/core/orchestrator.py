"""The orchestrator: Orion's decision loop.

Given a request, it finds candidate capabilities, ranks them by what has
actually worked before (learned from the outcome log), runs the best one with
retries/breaker/timeout, and fails over to the next candidate on error. Every
attempt is recorded, so the next decision is better informed. Sensitive
capabilities are never run without explicit confirmation.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from ..config import Settings, load_settings
from ..learning.outcomes import OutcomeStore
from .capability import Capability
from .errors import (
    ConfirmationRequired,
    NoCapability,
    Outcome,
    format_exc,
)
from .policy import Policy
from .registry import Registry
from .resilience import CircuitBreaker, run_resilient


@dataclass
class Request:
    intent: str
    params: dict = field(default_factory=dict)
    confirm: bool = False            # human confirmation for sensitive capabilities
    capability: str | None = None    # pin to a specific capability


@dataclass
class Result:
    ok: bool
    intent: str
    capability: str | None
    value: Any = None
    error: str | None = None
    trace: list[dict] = field(default_factory=list)   # each capability tried

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "intent": self.intent,
            "capability": self.capability,
            "value": self.value,
            "error": self.error,
            "trace": self.trace,
        }


class Orchestrator:
    def __init__(self, registry: Registry | None = None,
                 settings: Settings | None = None,
                 outcomes: OutcomeStore | None = None,
                 policy: Policy | None = None) -> None:
        self.settings = settings or load_settings()
        self.registry = registry or Registry()
        self.outcomes = outcomes or OutcomeStore(self.settings.outcomes_path)
        self.policy = policy or Policy.load(self.settings.policy_path)
        self.breaker = CircuitBreaker(
            threshold=self.settings.breaker_threshold,
            cooldown=self.settings.breaker_cooldown,
        )

    # -- registration pass-through ------------------------------------- #
    def register(self, cap: Capability) -> Capability:
        return self.registry.register(cap)

    # -- ranking (the "gets smarter" part) ----------------------------- #
    def rank(self, candidates: list[Capability]) -> list[Capability]:
        return sorted(
            candidates,
            key=lambda c: self.outcomes.ranking_score(
                c.name, min_samples=self.settings.min_samples_for_ranking),
            reverse=True,
        )

    # -- main entry ---------------------------------------------------- #
    def handle(self, request: Request) -> Result:
        intent = (f"capability:{request.capability}"
                  if request.capability else request.intent)
        candidates = [c for c in self.registry.candidates(intent)
                      if not self.policy.is_disabled(c.name)]
        if not candidates:
            return Result(ok=False, intent=request.intent, capability=None,
                          error=str(NoCapability(f"no capability for {request.intent!r}")))

        result = Result(ok=False, intent=request.intent, capability=None)
        for cap in self.rank(candidates):
            if cap.sensitive and not request.confirm:
                result.trace.append({"capability": cap.name, "skipped": "confirmation_required"})
                result.error = str(ConfirmationRequired(
                    f"{cap.name!r} is sensitive; pass confirm=True to run it"))
                continue

            started = time.time()
            try:
                value, attempts = run_resilient(
                    lambda c=cap: c(request.params),
                    key=cap.name,
                    breaker=self.breaker,
                    max_attempts=self.settings.max_attempts,
                    backoff_base=self.settings.backoff_base,
                    timeout=self.settings.call_timeout,
                )
                latency = (time.time() - started) * 1000.0
                self.outcomes.record(Outcome(
                    capability=cap.name, intent=request.intent, ok=True,
                    latency_ms=latency, attempts=attempts))
                result.ok = True
                result.capability = cap.name
                result.value = value
                result.trace.append({"capability": cap.name, "ok": True,
                                     "attempts": attempts, "latency_ms": round(latency, 1)})
                return result
            except Exception as exc:  # noqa: BLE001
                latency = (time.time() - started) * 1000.0
                self.outcomes.record(Outcome.from_exception(
                    capability=cap.name, intent=request.intent,
                    latency_ms=latency, exc=exc, attempts=self.settings.max_attempts))
                result.error = format_exc(exc)
                result.trace.append({"capability": cap.name, "ok": False,
                                     "error": result.error,
                                     "breaker": self.breaker.state(cap.name)})
                # fail over to the next candidate
        return result

    def ask(self, text: str, **params) -> Result:
        """Convenience: route free-text intent with params."""
        return self.handle(Request(intent=text, params=params))
