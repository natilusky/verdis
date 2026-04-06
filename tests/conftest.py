"""Shared test fixtures for Verdis."""

from __future__ import annotations

import pytest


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
