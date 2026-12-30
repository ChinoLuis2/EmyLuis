import pytest

from orion.core.resilience import CircuitBreaker, run_resilient
from orion.core.errors import CircuitOpen


def _noop_sleep(_):
    pass


def test_retries_then_succeeds():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ValueError("transient")
        return "ok"

    br = CircuitBreaker()
    value, attempts = run_resilient(flaky, key="k", breaker=br,
                                    max_attempts=3, sleep=_noop_sleep)
    assert value == "ok" and attempts == 3


def test_exhausts_attempts_and_raises_last():
    def always_fail():
        raise RuntimeError("boom")

    br = CircuitBreaker()
    with pytest.raises(RuntimeError, match="boom"):
        run_resilient(always_fail, key="k", breaker=br, max_attempts=2, sleep=_noop_sleep)


def test_circuit_opens_after_threshold():
    br = CircuitBreaker(threshold=3, cooldown=999)
    for _ in range(3):
        br.record("svc", ok=False)
    assert br.state("svc") == "open"
    with pytest.raises(CircuitOpen):
        run_resilient(lambda: 1, key="svc", breaker=br, sleep=_noop_sleep)


def test_circuit_half_opens_after_cooldown():
    br = CircuitBreaker(threshold=2, cooldown=0)
    br.record("svc", ok=False)
    br.record("svc", ok=False)
    # cooldown 0 -> immediately allowed to probe again
    assert br.allow("svc") is True


def test_timeout():
    import time
    with pytest.raises(TimeoutError):
        run_resilient(lambda: time.sleep(0.3), key="slow",
                      breaker=CircuitBreaker(), max_attempts=1, timeout=0.05,
                      sleep=_noop_sleep)
