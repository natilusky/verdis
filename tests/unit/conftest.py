"""Unit test fixtures."""

from __future__ import annotations

import pytest

# Test files that need CWD isolation from the project-level .verdis.toml
_CONFIG_TEST_FILES = {"test_config_settings", "test_config_commands"}

# Test classes that manage their own chdir and should NOT be auto-isolated
_SELF_MANAGING_CLASSES = {"TestVerdisConfigTomlLoading"}


@pytest.fixture(autouse=True)
def _isolate_config_cwd(request, tmp_path, monkeypatch):
    """Isolate config tests from the project-level .verdis.toml.

    Tests in TestVerdisConfigTomlLoading explicitly call monkeypatch.chdir()
    themselves to set up their own TOML fixtures, so we skip auto-isolation
    for those. All other config tests get a clean CWD with no .verdis.toml.
    """
    basename = request.fspath.basename.replace(".py", "")
    if basename not in _CONFIG_TEST_FILES:
        return
    # Tests that manage their own chdir skip this fixture
    if request.node.cls and request.node.cls.__name__ in _SELF_MANAGING_CLASSES:
        return
    monkeypatch.chdir(tmp_path)
