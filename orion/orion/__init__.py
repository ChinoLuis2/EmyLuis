"""Orion — a unified, self-improving assistant orchestrator.

Orion routes a request to the right *capability*, runs it with resilience
(retries, circuit breakers, timeouts), learns from every outcome to route
better over time, and diagnoses its own recurring failures. Code-level fixes
are surfaced as reviewable proposals, never auto-applied — bounded autonomy
with a human in the loop for anything sensitive.
"""

from .core.orchestrator import Orchestrator
from .core.capability import Capability
from .core.registry import Registry

__version__ = "0.1.0"
__all__ = ["Orchestrator", "Capability", "Registry", "__version__"]
