"""Test Verdis package version."""

from __future__ import annotations


def test_version_exists():
    """Version string should be defined."""
    from verdis import __version__

    assert __version__ is not None
    assert isinstance(__version__, str)


def test_version_format():
    """Version should follow semver format."""
    from verdis import __version__

    parts = __version__.split(".")
    assert len(parts) == 3
    assert all(part.isdigit() for part in parts)


def test_app_name():
    """App name should be 'verdis'."""
    from verdis import __app_name__

    assert __app_name__ == "verdis"
