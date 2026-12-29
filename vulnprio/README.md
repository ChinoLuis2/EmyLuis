# VulnPrio

**Vulnerability ingestion & prioritization.** VulnPrio collects findings from
scanners you run against your own assets/lab and ranks them by *actionable*
priority — blending technical severity (CVSS), exploit probability (EPSS),
confirmed in-the-wild exploitation (CISA KEV), asset exposure and business
criticality.

> VulnPrio orchestrates **data**. It does not run attacks. Scanners (including
> the offensive forks in this workspace) run **separately**, against targets you
> are authorized to test, and VulnPrio ingests their output. This keeps the
> boundary clean and keeps AGPL-licensed scanners as separate processes.

## Stack
FastAPI + SQLAlchemy 2 + Postgres (SQLite for local dev) + a small vanilla-JS
dashboard.

## Quick start (local, no Postgres)

```bash
cd vulnprio
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open <http://localhost:8000/> for the dashboard, or `/docs` for the API.

### With Postgres (Docker)

```bash
docker compose up --build        # API on :8000, Postgres on :5432
```

## Try the ingestion

```bash
# Generic VulnPrio JSON
curl -F file=@samples/generic_findings.json http://localhost:8000/api/ingest/generic
# SARIF (CodeQL/Semgrep/...)
curl -F file=@samples/example.sarif.json    http://localhost:8000/api/ingest/sarif
# Nuclei JSON export (nuclei -je out.json)
curl -F file=@samples/nuclei_results.json   http://localhost:8000/api/ingest/nuclei
# Trivy JSON report (trivy ... -f json)
curl -F file=@samples/trivy_report.json     http://localhost:8000/api/ingest/trivy
# See them ranked
curl http://localhost:8000/api/findings
```

Built-in adapters: `generic`, `sarif`, `nuclei`, `trivy`. The offensive forks in
this workspace typically drive scanners like Nuclei/Trivy, so their results flow
straight in; anything else can be mapped to the `generic` shape or get its own
adapter (see below).

## Prioritization formula (transparent & tunable)

```
score = 100 * ( w_cvss·(cvss/10) + w_epss·epss + w_kev·kev
              + w_exposure·exposure + w_business·((criticality-1)/4) )
```

- Default weights: CVSS .30, EPSS .30, KEV .20, exposure .10, business .10.
- A **KEV-listed** finding is floored to 85 so confirmed-exploited issues always
  surface near the top.
- Exposure factor: internet 1.0, internal 0.5, isolated 0.2.
- All weights and the KEV floor are configurable (see `.env.example`).

## EPSS / KEV enrichment (offline)

The live FIRST EPSS and CISA KEV feeds are **not reachable from this cloud
sandbox's network**. Enrichment is therefore offline-first — upload the feed
files and VulnPrio re-enriches and rescores every finding:

```bash
# CISA KEV catalog (JSON)
curl -F file=@known_exploited_vulnerabilities.json http://localhost:8000/api/enrichment/kev
# FIRST EPSS export (CSV or JSON)
curl -F file=@epss_scores.csv                       http://localhost:8000/api/enrichment/epss
# Re-apply currently loaded feeds
curl -X POST http://localhost:8000/api/enrichment/reload
```

Alternatively point `VULNPRIO_KEV_FILE` / `VULNPRIO_EPSS_FILE` at local files, or
set `epss`/`kev` directly on each finding at ingestion time. A best-effort live
EPSS fetch exists for environments whose network allows `api.first.org`.

## API

| Method | Path | Purpose |
|--------|------|---------|
| GET  | `/health` | Status + registered ingest adapters |
| POST | `/api/assets` | Create/update an asset (exposure, criticality) |
| GET  | `/api/assets` | List assets |
| POST | `/api/ingest/{adapter}` | Upload findings (`sarif`, `generic`) |
| GET  | `/api/findings` | List findings, ranked; filter by `tier`,`status`,`min_score` |
| POST | `/api/findings/{id}/status` | Triage a finding |
| POST | `/api/rescore` | Recompute all priorities |
| POST | `/api/enrichment/kev` | Upload CISA KEV JSON; re-enrich + rescore |
| POST | `/api/enrichment/epss` | Upload FIRST EPSS CSV/JSON; re-enrich + rescore |
| POST | `/api/enrichment/reload` | Re-apply loaded feeds to all findings |

## Adding a per-tool adapter

Each offensive fork (run against your lab) can get its own adapter that maps its
output to the normalized finding shape. Subclass `IngestAdapter` in
`app/ingest/`, implement `parse()`, and `register()` it — it becomes available at
`/api/ingest/<name>`. See `app/ingest/sarif.py` for a worked example.

## Tests

```bash
python -m pytest -q
```
