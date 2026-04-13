"""Test Verdis package version."""

from __future__ import annotations

import re


def test_version_exists():
    """Version string should be defined."""
    from verdis import __version__

    assert __version__ is not None
    assert isinstance(__version__, str)


def test_version_format():
    """Version should follow semver or hatch-vcs dev format."""
    from verdis import __version__

    # Matches release "1.2.3" or hatch-vcs dev "0.0.1.post1.dev73+gabcdef1.d20260413"
    pattern = r"^\d+\.\d+\.\d+(\.post\d+)?(\.dev\d+\+g[0-9a-f]+(\.d\d+)?)?$"
    assert re.match(pattern, __version__), f"Unexpected version format: {__version__}"


def test_app_name():
    """App name should be 'verdis'."""
    from verdis import __app_name__

    assert __app_name__ == "verdis"
