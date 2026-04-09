"""Shared test fixtures and configuration for Verdis."""

from __future__ import annotations

import os

import pytest
from hypothesis import HealthCheck, Verbosity, settings

# ---------------------------------------------------------------------------
# Hypothesis profiles: ci / dev / debug
# ---------------------------------------------------------------------------
settings.register_profile(
    "ci",
    max_examples=1000,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "dev",
    max_examples=50,
    deadline=500,
)
settings.register_profile(
    "debug",
    max_examples=10,
    verbosity=Verbosity.verbose,
    deadline=None,
)
settings.load_profile(os.getenv("HYPOTHESIS_PROFILE", "dev"))


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def sample_python_code() -> str:
    """Sample Python code for testing analysis."""
    return '''
def calculate_total(items: list[dict]) -> float:
    """Calculate total price of items."""
    total = 0.0
    for item in items:
        total += item["price"] * item["quantity"]
    return total
'''


@pytest.fixture()
def sample_project_path(tmp_path):
    """Create a temporary project directory for testing."""
    src = tmp_path / "src"
    src.mkdir()
    main_py = src / "main.py"
    main_py.write_text("print('hello')\n")
    return tmp_path
