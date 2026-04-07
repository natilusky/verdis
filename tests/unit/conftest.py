"""Unit test fixtures."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_config_cwd(request, tmp_path, monkeypatch):
    """Isolate config tests from the project-level .verdis.toml.

    Tests in TestVerdisConfigTomlLoading explicitly call monkeypatch.chdir()
    themselves to set up their own TOML fixtures, so we skip auto-isolation
    for those. All other config tests get a clean CWD with no .verdis.toml.
    """
    # Only apply to config settings tests
    if "test_config_settings" not in request.fspath.basename:
        return
    # Tests that manage their own chdir (TOML loading tests) skip this fixture
    if request.node.cls and request.node.cls.__name__ == "TestVerdisConfigTomlLoading":
        return
    monkeypatch.chdir(tmp_path)
