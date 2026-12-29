"""EPSS / CISA KEV enrichment.

The live feeds (FIRST EPSS, CISA KEV) are not reachable from this sandbox's
network, so enrichment is **offline-first**: load a KEV catalog and/or an EPSS
snapshot from local files and look CVEs up against them. Live-fetch helpers are
included for environments whose network allows those hosts; they fail soft.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .config import settings

# --- Offline loaders -------------------------------------------------------


def load_kev_set(path: str | None = None) -> set[str]:
    """Return the set of KEV CVE IDs from a local CISA KEV JSON file.

    Accepts the official schema ({"vulnerabilities": [{"cveID": ...}]}) or a
    plain JSON list of CVE strings.
    """
    path = path or settings.kev_file
    if not path or not Path(path).exists():
        return set()
    data = json.loads(Path(path).read_text())
    if isinstance(data, dict):
        return {v["cveID"].upper() for v in data.get("vulnerabilities", []) if v.get("cveID")}
    if isinstance(data, list):
        return {str(x).upper() for x in data}
    return set()


def load_epss_map(path: str | None = None) -> dict[str, float]:
    """Return {CVE: epss} from a local EPSS CSV (cve,epss,percentile) or JSON."""
    path = path or settings.epss_file
    if not path or not Path(path).exists():
        return {}
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text())
        rows = data.get("data", data) if isinstance(data, dict) else data
        return {r["cve"].upper(): float(r["epss"]) for r in rows if r.get("cve")}
    # CSV (the FIRST EPSS daily export is CSV with a comment header line).
    out: dict[str, float] = {}
    for line in p.read_text().splitlines():
        if not line or line.startswith("#") or line.lower().startswith("cve,"):
            continue
        parts = line.split(",")
        if len(parts) >= 2:
            try:
                out[parts[0].strip().upper()] = float(parts[1])
            except ValueError:
                continue
    return out


# --- Live fetch (only works where the network allows these hosts) ----------


def fetch_epss_live(cves: list[str]) -> dict[str, float]:
    """Best-effort live EPSS lookup via api.first.org. Returns {} on failure."""
    if not cves:
        return {}
    try:
        import httpx

        resp = httpx.get(
            "https://api.first.org/data/v1/epss",
            params={"cve": ",".join(cves[:100])},
            timeout=10.0,
        )
        resp.raise_for_status()
        return {d["cve"].upper(): float(d["epss"]) for d in resp.json().get("data", [])}
    except Exception:
        return {}


# --- Apply -----------------------------------------------------------------


def enrich(cve: str | None, kev_set: set[str], epss_map: dict[str, float]) -> dict:
    """Return enrichment fields for a CVE: {"kev": bool, "epss": float|None}."""
    if not cve:
        return {"kev": False, "epss": None}
    key = cve.upper()
    return {"kev": key in kev_set, "epss": epss_map.get(key)}
