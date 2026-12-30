"""Structured errors and outcome records used across Lars."""

from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field, asdict
from typing import Any


class LarsError(Exception):
    """Base class for Lars errors."""


class CapabilityError(LarsError):
    """A capability failed while handling a request."""


class CircuitOpen(LarsError):
    """A capability's circuit breaker is open; the call was not attempted."""


class NoCapability(LarsError):
    """No registered capability can serve the request."""


class ConfirmationRequired(LarsError):
    """A sensitive capability needs explicit human confirmation."""


@dataclass
class Outcome:
    """One recorded capability invocation — the raw material for learning."""

    capability: str
    intent: str
    ok: bool
    latency_ms: float
    ts: float = field(default_factory=time.time)
    error_type: str | None = None
    error_msg: str | None = None
    attempts: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_exception(cls, *, capability: str, intent: str, latency_ms: float,
                       exc: BaseException, attempts: int) -> "Outcome":
        return cls(
            capability=capability,
            intent=intent,
            ok=False,
            latency_ms=latency_ms,
            error_type=type(exc).__name__,
            error_msg=str(exc)[:500],
            attempts=attempts,
        )


def format_exc(exc: BaseException) -> str:
    return "".join(traceback.format_exception_only(type(exc), exc)).strip()
