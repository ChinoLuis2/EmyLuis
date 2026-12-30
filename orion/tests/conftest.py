import pytest

from orion.config import Settings
from orion.core.orchestrator import Orchestrator


@pytest.fixture
def settings(tmp_path):
    return Settings(home=tmp_path, backoff_base=0.0, breaker_cooldown=0.0).ensure_dirs()


@pytest.fixture
def orch(settings):
    return Orchestrator(settings=settings)
