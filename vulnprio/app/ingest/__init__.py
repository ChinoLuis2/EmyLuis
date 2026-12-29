"""Ingestion adapters. Importing this package registers the built-in adapters."""
from . import generic, nuclei, sarif, trivy  # noqa: F401  (side effect: register())
from .base import ADAPTERS, IngestAdapter, register

__all__ = ["ADAPTERS", "IngestAdapter", "register"]
