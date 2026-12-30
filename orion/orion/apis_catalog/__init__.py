"""Orion integration: discover and query free external APIs.

Distilled from the public-apis/public-apis catalogue (MIT). See
:mod:`.catalog` for the runtime query API and :mod:`.parser` for the builder.
"""

from .catalog import (
    auth_types,
    categories,
    format_entries,
    no_auth,
    search,
    stats,
)

__all__ = [
    "search",
    "no_auth",
    "categories",
    "auth_types",
    "stats",
    "format_entries",
]
