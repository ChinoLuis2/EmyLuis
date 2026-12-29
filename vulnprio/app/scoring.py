"""Vulnerability prioritization engine.

The priority of a finding blends five normalized (0..1) components:

  - CVSS base score   -> technical severity           (cvss_base / 10)
  - EPSS              -> probability of exploitation   (0..1 as given)
  - CISA KEV          -> confirmed exploited in wild   (1 if listed else 0)
  - Asset exposure    -> how reachable the asset is    (internet > internal > isolated)
  - Business value    -> criticality of the asset      ((criticality - 1) / 4)

score = 100 * sum(weight_i * component_i)

A KEV-listed finding is floored to `settings.kev_floor` so confirmed-exploited
issues always rank near the top regardless of the other inputs.

The formula is intentionally simple and inspectable — every input and weight is
visible, so an operator can see *why* a finding ranks where it does.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import settings

EXPOSURE_FACTOR = {"internet": 1.0, "internal": 0.5, "isolated": 0.2}

TIERS = [
    (80.0, "critical"),
    (60.0, "high"),
    (40.0, "medium"),
    (20.0, "low"),
    (0.0, "info"),
]


@dataclass
class ScoreInput:
    cvss_base: float | None = None          # 0..10
    epss: float | None = None               # 0..1
    kev: bool = False
    exposure: str = "internal"              # internet | internal | isolated
    business_criticality: int = 3           # 1..5


@dataclass
class ScoreResult:
    score: float
    tier: str
    components: dict[str, float]


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def tier_for(score: float) -> str:
    for threshold, name in TIERS:
        if score >= threshold:
            return name
    return "info"


def compute_priority(inp: ScoreInput) -> ScoreResult:
    cvss_n = _clamp((inp.cvss_base or 0.0) / 10.0)
    epss_n = _clamp(inp.epss or 0.0)
    kev_n = 1.0 if inp.kev else 0.0
    exposure_n = EXPOSURE_FACTOR.get(inp.exposure, 0.5)
    business_n = _clamp(((inp.business_criticality or 3) - 1) / 4.0)

    components = {
        "cvss": round(settings.w_cvss * cvss_n, 4),
        "epss": round(settings.w_epss * epss_n, 4),
        "kev": round(settings.w_kev * kev_n, 4),
        "exposure": round(settings.w_exposure * exposure_n, 4),
        "business": round(settings.w_business * business_n, 4),
    }
    raw = sum(components.values())
    score = round(raw * 100.0, 1)

    if inp.kev:
        score = max(score, settings.kev_floor)

    return ScoreResult(score=score, tier=tier_for(score), components=components)
