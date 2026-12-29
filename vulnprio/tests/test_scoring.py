from app.scoring import ScoreInput, compute_priority, tier_for


def test_kev_is_floored_high():
    # Even a low-CVSS finding, if KEV-listed, must surface near the top.
    r = compute_priority(ScoreInput(cvss_base=3.0, epss=0.01, kev=True))
    assert r.score >= 85.0
    assert r.tier == "critical"


def test_internet_exposure_outranks_isolated():
    base = dict(cvss_base=7.0, epss=0.2, kev=False, business_criticality=3)
    internet = compute_priority(ScoreInput(exposure="internet", **base)).score
    isolated = compute_priority(ScoreInput(exposure="isolated", **base)).score
    assert internet > isolated


def test_higher_epss_increases_score():
    low = compute_priority(ScoreInput(cvss_base=7.0, epss=0.01)).score
    high = compute_priority(ScoreInput(cvss_base=7.0, epss=0.95)).score
    assert high > low


def test_empty_finding_is_low_and_info():
    # No CVSS/EPSS/KEV: only the small asset-context baseline contributes.
    r = compute_priority(ScoreInput())
    assert r.score < 20.0
    assert r.tier == "info"


def test_isolated_low_value_asset_stays_minimal():
    # Isolated, lowest-criticality asset with no vuln data -> near zero, info.
    r = compute_priority(ScoreInput(exposure="isolated", business_criticality=1))
    assert r.score < 5.0
    assert r.tier == "info"


def test_tiers_are_ordered():
    assert tier_for(95) == "critical"
    assert tier_for(65) == "high"
    assert tier_for(45) == "medium"
    assert tier_for(25) == "low"
    assert tier_for(5) == "info"
