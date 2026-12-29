"""Ingestion adapters. Importing this package registers the built-in adapters."""
from . import generic, sarif  # noqa: F401  (side effect: register())
from .base import ADAPTERS, IngestAdapter, register

__all__ = ["ADAPTERS", "IngestAdapter", "register"]
