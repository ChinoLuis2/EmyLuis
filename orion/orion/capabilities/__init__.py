"""Orion capabilities: built-in modules and adapters to external projects."""

from .builtin import register_builtin
from .compute import register_compute
from .external import register_external
from .introspection import register_introspection
from .text import register_text

__all__ = [
    "register_builtin",
    "register_text",
    "register_compute",
    "register_introspection",
    "register_external",
]
