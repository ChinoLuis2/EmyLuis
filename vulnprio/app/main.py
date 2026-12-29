"""VulnPrio API + dashboard.

VulnPrio ingests findings produced by scanners (run separately against your own
lab/assets) and ranks them by actionable priority. It orchestrates DATA — it
does not run attacks itself.
"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ingest  # noqa: F401  (registers adapters)
from .config import settings
from .db import get_db, init_db
from .ingest.base import ADAPTERS
from .models import Asset, Finding, FindingStatus
from .schemas import (
    AssetCreate,
    AssetOut,
    FindingOut,
    IngestResult,
    StatusUpdate,
)
from .service import reenrich_all, rescore_all, upsert_findings

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="VulnPrio", version="0.1.0",
              description="Vulnerability ingestion & prioritization",
              lifespan=lifespan)

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "adapters": sorted(ADAPTERS)}


# --- Assets ----------------------------------------------------------------


@app.post("/api/assets", response_model=AssetOut)
def create_asset(payload: AssetCreate, db: Session = Depends(get_db)) -> Asset:
    existing = db.scalar(select(Asset).where(Asset.identifier == payload.identifier))
    if existing:
        for k, v in payload.model_dump().items():
            setattr(existing, k, v)
        db.commit()
        db.refresh(existing)
        return existing
    asset = Asset(**payload.model_dump())
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@app.get("/api/assets", response_model=list[AssetOut])
def list_assets(db: Session = Depends(get_db)) -> list[Asset]:
    return list(db.scalars(select(Asset).order_by(Asset.name)))


# --- Ingestion -------------------------------------------------------------


@app.post("/api/ingest/{adapter}", response_model=IngestResult)
async def ingest_findings(
    adapter: str, file: UploadFile, db: Session = Depends(get_db)
) -> IngestResult:
    if adapter not in ADAPTERS:
        raise HTTPException(404, f"Unknown adapter '{adapter}'. Known: {sorted(ADAPTERS)}")
    try:
        data = json.loads((await file.read()).decode())
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise HTTPException(400, f"Invalid JSON: {e}") from e

    try:
        items = ADAPTERS[adapter].parse(data)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e

    findings, created, updated = upsert_findings(db, items)
    return IngestResult(
        source_tool=adapter, received=len(items), created=created,
        updated=updated, findings=findings,
    )


# --- Findings --------------------------------------------------------------


@app.get("/api/findings", response_model=list[FindingOut])
def list_findings(
    status: FindingStatus | None = None,
    tier: str | None = None,
    min_score: float = 0.0,
    db: Session = Depends(get_db),
) -> list[Finding]:
    stmt = select(Finding).where(Finding.priority_score >= min_score)
    if status:
        stmt = stmt.where(Finding.status == status)
    if tier:
        stmt = stmt.where(Finding.priority_tier == tier)
    stmt = stmt.order_by(Finding.priority_score.desc())
    return list(db.scalars(stmt))


@app.post("/api/findings/{finding_id}/status", response_model=FindingOut)
def set_status(
    finding_id: int, payload: StatusUpdate, db: Session = Depends(get_db)
) -> Finding:
    finding = db.get(Finding, finding_id)
    if not finding:
        raise HTTPException(404, "Finding not found")
    finding.status = payload.status
    db.commit()
    db.refresh(finding)
    return finding


@app.post("/api/rescore")
def rescore(db: Session = Depends(get_db)) -> dict:
    return {"rescored": rescore_all(db)}


# --- Enrichment (EPSS / KEV feed files) ------------------------------------


def _save_feed(file: UploadFile, filename: str) -> str:
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    dest = data_dir / filename
    dest.write_bytes(file.file.read())
    return str(dest)


@app.post("/api/enrichment/kev")
def upload_kev(file: UploadFile, db: Session = Depends(get_db)) -> dict:
    """Upload a CISA KEV JSON catalog, then re-enrich and rescore findings."""
    settings.kev_file = _save_feed(file, "kev.json")
    return {"kev_file": settings.kev_file, **reenrich_all(db)}


@app.post("/api/enrichment/epss")
def upload_epss(file: UploadFile, db: Session = Depends(get_db)) -> dict:
    """Upload a FIRST EPSS export (CSV or JSON), then re-enrich and rescore."""
    suffix = "json" if (file.filename or "").endswith(".json") else "csv"
    settings.epss_file = _save_feed(file, f"epss.{suffix}")
    return {"epss_file": settings.epss_file, **reenrich_all(db)}


@app.post("/api/enrichment/reload")
def enrichment_reload(db: Session = Depends(get_db)) -> dict:
    """Re-apply the currently configured KEV/EPSS feeds to all findings."""
    return reenrich_all(db)


# --- Dashboard -------------------------------------------------------------

if STATIC_DIR.exists():
    app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=True), name="ui")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    page = STATIC_DIR / "index.html"
    if page.exists():
        return page.read_text()
    return "<h1>VulnPrio</h1><p>See /docs for the API.</p>"
