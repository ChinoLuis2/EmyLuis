"""Execution-time autonomy: retries, circuit breakers and timeouts.

This is where Orion "self-corrects" at runtime — transient failures are retried
with backoff, a repeatedly-failing capability is temporarily taken out of
service (circuit breaker) so the system degrades gracefully instead of hammering
a broken path, and every call is time-bounded. None of this modifies code; it
makes the running system robust.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from typing import Any, Callable

from .errors import CircuitOpen


@dataclass
class CircuitBreaker:
    """Per-key breaker: opens after ``threshold`` consecutive failures and
    half-opens after ``cooldown`` seconds to probe recovery."""

    threshold: int = 5
    cooldown: float = 30.0
    _fails: dict[str, int] = field(default_factory=dict)
    _opened_at: dict[str, float] = field(default_factory=dict)

    def allow(self, key: str) -> bool:
        opened = self._opened_at.get(key)
        if opened is None:
            return True
        if time.time() - opened >= self.cooldown:
            # half-open: allow a single probe
            self._opened_at.pop(key, None)
            self._fails[key] = self.threshold - 1
            return True
        return False

    def record(self, key: str, ok: bool) -> None:
        if ok:
            self._fails.pop(key, None)
            self._opened_at.pop(key, None)
            return
        n = self._fails.get(key, 0) + 1
        self._fails[key] = n
        if n >= self.threshold:
            self._opened_at[key] = time.time()

    def state(self, key: str) -> str:
        if key in self._opened_at:
            return "open"
        return "closed" if self._fails.get(key, 0) == 0 else "degraded"


def _call_with_timeout(fn: Callable[[], Any], timeout: float) -> Any:
    if not timeout or timeout <= 0:
        return fn()
    with ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(fn)
        try:
            return fut.result(timeout=timeout)
        except FutureTimeout:
            raise TimeoutError(f"call exceeded {timeout:.1f}s") from None


def run_resilient(
    fn: Callable[[], Any],
    *,
    key: str,
    breaker: CircuitBreaker,
    max_attempts: int = 3,
    backoff_base: float = 0.2,
    timeout: float = 30.0,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[Any, int]:
    """Run ``fn`` with breaker + retries + timeout.

    Returns ``(result, attempts)``. Raises :class:`CircuitOpen` if the breaker is
    open, or the last exception if every attempt fails.
    """
    if not breaker.allow(key):
        raise CircuitOpen(f"circuit open for {key!r}")

    last: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            result = _call_with_timeout(fn, timeout)
            breaker.record(key, ok=True)
            return result, attempt
        except Exception as exc:  # noqa: BLE001 - we classify by retrying
            last = exc
            breaker.record(key, ok=False)
            if attempt < max_attempts:
                sleep(backoff_base * (2 ** (attempt - 1)))
    assert last is not None
    raise last
