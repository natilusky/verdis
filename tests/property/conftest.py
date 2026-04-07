"""Conftest for property-based tests — isolates CWD from project .verdis.toml."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_config_cwd(tmp_path, monkeypatch):
    """Change CWD to a temp dir so VerdisConfig() never picks up .verdis.toml."""
    monkeypatch.chdir(tmp_path)
