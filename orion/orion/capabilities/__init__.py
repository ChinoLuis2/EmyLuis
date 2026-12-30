"""Orion capabilities: built-in modules and adapters to external projects."""

from .builtin import register_builtin
from .external import register_external

__all__ = ["register_builtin", "register_external"]
