"""Application configuration.

Scoring weights and tier thresholds are configurable here (or via environment
variables) so the prioritization formula stays transparent and tunable.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VULNPRIO_", env_file=".env", extra="ignore")

    # Database. Defaults to a local SQLite file so the app runs with no extra
    # services; docker-compose overrides this with Postgres.
    database_url: str = "sqlite:///./vulnprio.db"

    # Prioritization weights (should sum to 1.0). Each component is normalized
    # to 0..1 before weighting. See app/scoring.py.
    w_cvss: float = 0.30
    w_epss: float = 0.30
    w_kev: float = 0.20
    w_exposure: float = 0.10
    w_business: float = 0.10

    # A finding listed in CISA KEV (known exploited) is forced to at least this
    # score, so confirmed-exploited issues always surface near the top.
    kev_floor: float = 85.0

    # Optional local data files for offline enrichment (this sandbox cannot
    # reach the live EPSS/KEV feeds). See app/enrichment.py.
    kev_file: str | None = None
    epss_file: str | None = None

    # Directory where uploaded KEV/EPSS feed files are stored.
    data_dir: str = "./data"


settings = Settings()
