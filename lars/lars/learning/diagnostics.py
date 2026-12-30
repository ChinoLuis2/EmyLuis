"""Self-diagnosis: turn the outcome log into an actionable picture of health."""

from __future__ import annotations

from dataclasses import dataclass, field

from .outcomes import OutcomeStore


@dataclass
class Finding:
    capability: str
    error_type: str
    count: int
    recommendation: str


@dataclass
class Diagnosis:
    healthy: bool
    findings: list[Finding] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "healthy": self.healthy,
            "summary": self.summary,
            "findings": [f.__dict__ for f in self.findings],
        }


def diagnose(outcomes: OutcomeStore, *, fail_threshold: int = 3) -> Diagnosis:
    """Inspect recent outcomes and recommend an action per recurring failure.

    Recommendations are intentionally conservative — a human (or the gated
    self-heal) decides whether to act.
    """
    clusters = outcomes.failure_clusters()
    findings: list[Finding] = []
    for cap, err, n in clusters:
        if n < fail_threshold:
            continue
        if err in ("TimeoutError",):
            rec = "raise call_timeout or make the capability faster"
        elif err in ("CircuitOpen",):
            rec = "dependency is flapping; investigate upstream"
        elif err in ("ModuleNotFoundError", "ImportError"):
            rec = "optional dependency missing; install it or disable the capability"
        elif err in ("ConnectionError", "OSError"):
            rec = "network/resource issue; check connectivity or credentials"
        else:
            rec = "recurring failure; review the capability or temporarily disable it"
        findings.append(Finding(capability=cap, error_type=err, count=n, recommendation=rec))

    healthy = not findings
    summary = ("All capabilities healthy." if healthy else
               f"{len(findings)} capability issue(s) need attention.")
    return Diagnosis(healthy=healthy, findings=findings, summary=summary)
