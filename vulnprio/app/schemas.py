"""Pydantic v2 schemas (API input/output)."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from .models import Exposure, FindingStatus


class AssetCreate(BaseModel):
    name: str
    identifier: str
    exposure: Exposure = Exposure.internal
    business_criticality: int = Field(default=3, ge=1, le=5)


class AssetOut(AssetCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: dt.datetime


class FindingCreate(BaseModel):
    """Normalized finding — every ingestion adapter emits this shape."""

    title: str
    description: str | None = None
    source_tool: str = "manual"
    asset_identifier: str | None = None   # matched/created into an Asset
    cve: str | None = None
    cvss_base: float | None = Field(default=None, ge=0, le=10)
    cvss_vector: str | None = None
    epss: float | None = Field(default=None, ge=0, le=1)
    kev: bool = False
    evidence: str | None = None
    raw: dict | None = None


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str | None
    source_tool: str
    asset_id: int | None
    cve: str | None
    cvss_base: float | None
    epss: float | None
    kev: bool
    status: FindingStatus
    priority_score: float
    priority_tier: str
    created_at: dt.datetime


class StatusUpdate(BaseModel):
    status: FindingStatus


class IngestResult(BaseModel):
    source_tool: str
    received: int
    created: int
    updated: int
    findings: list[FindingOut]
