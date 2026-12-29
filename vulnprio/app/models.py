"""ORM models."""
from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Exposure(str, enum.Enum):
    internet = "internet"      # reachable from the public internet
    internal = "internal"      # internal network only
    isolated = "isolated"      # air-gapped / lab-only


class FindingStatus(str, enum.Enum):
    open = "open"
    triaged = "triaged"
    fixed = "fixed"
    accepted = "accepted"      # risk accepted / won't fix
    false_positive = "false_positive"


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    identifier: Mapped[str] = mapped_column(String(512), unique=True)  # host, URL, IP
    exposure: Mapped[Exposure] = mapped_column(Enum(Exposure), default=Exposure.internal)
    # Business criticality 1 (low) .. 5 (critical).
    business_criticality: Mapped[int] = mapped_column(Integer, default=3)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    findings: Mapped[list["Finding"]] = relationship(back_populates="asset")


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (UniqueConstraint("fingerprint", name="uq_finding_fingerprint"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(512))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    source_tool: Mapped[str] = mapped_column(String(128), default="manual")

    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), default=None)
    asset: Mapped["Asset | None"] = relationship(back_populates="findings")

    cve: Mapped[str | None] = mapped_column(String(32), default=None)
    cvss_base: Mapped[float | None] = mapped_column(Float, default=None)   # 0..10
    cvss_vector: Mapped[str | None] = mapped_column(String(128), default=None)
    epss: Mapped[float | None] = mapped_column(Float, default=None)        # 0..1
    kev: Mapped[bool] = mapped_column(default=False)

    status: Mapped[FindingStatus] = mapped_column(Enum(FindingStatus), default=FindingStatus.open)
    evidence: Mapped[str | None] = mapped_column(Text, default=None)
    raw: Mapped[dict | None] = mapped_column(JSON, default=None)

    # Deterministic key for de-duplication across repeated scans.
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)

    priority_score: Mapped[float] = mapped_column(Float, default=0.0)
    priority_tier: Mapped[str] = mapped_column(String(16), default="info")

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
