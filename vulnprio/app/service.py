"""Core service layer: upsert findings with dedup, enrichment and scoring."""
from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import enrichment
from .models import Asset, Exposure, Finding
from .schemas import FindingCreate
from .scoring import ScoreInput, compute_priority


def fingerprint(fc: FindingCreate) -> str:
    """Stable identity for a finding across repeated scans."""
    basis = "|".join([
        fc.source_tool or "",
        (fc.cve or fc.title or "").upper(),
        fc.asset_identifier or "",
    ])
    return hashlib.sha256(basis.encode()).hexdigest()


def get_or_create_asset(db: Session, identifier: str | None) -> Asset | None:
    if not identifier:
        return None
    asset = db.scalar(select(Asset).where(Asset.identifier == identifier))
    if asset is None:
        asset = Asset(name=identifier, identifier=identifier, exposure=Exposure.internal)
        db.add(asset)
        db.flush()
    return asset


def score_finding(finding: Finding, asset: Asset | None) -> None:
    result = compute_priority(ScoreInput(
        cvss_base=finding.cvss_base,
        epss=finding.epss,
        kev=finding.kev,
        exposure=asset.exposure.value if asset else "internal",
        business_criticality=asset.business_criticality if asset else 3,
    ))
    finding.priority_score = result.score
    finding.priority_tier = result.tier


def upsert_findings(
    db: Session, items: list[FindingCreate], source_tool: str | None = None
) -> tuple[list[Finding], int, int]:
    """Insert new findings or update existing ones (matched by fingerprint).

    Returns (findings, created_count, updated_count).
    """
    kev_set = enrichment.load_kev_set()
    epss_map = enrichment.load_epss_map()

    out: list[Finding] = []
    created = updated = 0

    for fc in items:
        if source_tool:
            fc.source_tool = source_tool

        # Offline enrichment fills EPSS/KEV when not already provided.
        enr = enrichment.enrich(fc.cve, kev_set, epss_map)
        if fc.epss is None and enr["epss"] is not None:
            fc.epss = enr["epss"]
        if enr["kev"]:
            fc.kev = True

        fp = fingerprint(fc)
        asset = get_or_create_asset(db, fc.asset_identifier)
        finding = db.scalar(select(Finding).where(Finding.fingerprint == fp))

        if finding is None:
            finding = Finding(fingerprint=fp)
            db.add(finding)
            created += 1
        else:
            updated += 1

        finding.title = fc.title
        finding.description = fc.description
        finding.source_tool = fc.source_tool
        finding.asset_id = asset.id if asset else None
        finding.cve = fc.cve
        finding.cvss_base = fc.cvss_base
        finding.cvss_vector = fc.cvss_vector
        finding.epss = fc.epss
        finding.kev = fc.kev
        finding.evidence = fc.evidence
        finding.raw = fc.raw

        score_finding(finding, asset)
        out.append(finding)

    db.commit()
    for f in out:
        db.refresh(f)
    return out, created, updated


def rescore_all(db: Session) -> int:
    """Recompute priority for every finding (e.g. after changing asset data)."""
    findings = list(db.scalars(select(Finding)))
    for f in findings:
        score_finding(f, f.asset)
    db.commit()
    return len(findings)


def reenrich_all(db: Session) -> dict:
    """Re-apply EPSS/KEV from the current feed files to every finding, rescore.

    Call this after uploading/updating the KEV or EPSS data files.
    """
    kev_set = enrichment.load_kev_set()
    epss_map = enrichment.load_epss_map()
    findings = list(db.scalars(select(Finding)))
    enriched = 0
    for f in findings:
        if f.cve:
            enr = enrichment.enrich(f.cve, kev_set, epss_map)
            if enr["kev"]:
                f.kev = True
            if enr["epss"] is not None:
                f.epss = enr["epss"]
            if enr["kev"] or enr["epss"] is not None:
                enriched += 1
        score_finding(f, f.asset)
    db.commit()
    return {
        "findings": len(findings),
        "enriched": enriched,
        "kev_entries": len(kev_set),
        "epss_entries": len(epss_map),
    }
