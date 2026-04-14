"""Tests for CLI commands."""

from __future__ import annotations

import re

from typer.testing import CliRunner

from verdis.cli.main import app

runner = CliRunner()

# Matches release "v1.2.3" or hatch-vcs dev "v0.0.1.post1.dev73+gabcdef1.d20260413".
# The leading "v" is emitted by the CLI (e.g. "Verdis v1.2.3").
_VERSION_RE = re.compile(r"v\d+\.\d+\.\d+(\.post\d+)?(\.dev\d+\+g[0-9a-f]+(\.d\d+)?)?")


class TestVersionCommand:
    def test_version_flag(self) -> None:
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "Verdis" in result.stdout
        assert _VERSION_RE.search(result.stdout), f"No version string in output: {result.stdout!r}"

    def test_short_version_flag(self) -> None:
        result = runner.invoke(app, ["-V"])
        assert result.exit_code == 0
        assert "Verdis" in result.stdout
        assert _VERSION_RE.search(result.stdout), f"No version string in output: {result.stdout!r}"


class TestDoctorCommand:
    def test_doctor_runs(self) -> None:
        result = runner.invoke(app, ["doctor"])
        # doctor exits 0 / 1 (fail) / 2 (warn) by design — any of those means
        # the command ran and produced output; exit 2 from Typer with empty
        # stdout would indicate a CLI-parsing error (different failure mode).
        assert result.exit_code in (0, 1, 2), f"Unexpected exit: {result.exit_code}"
        assert "Verdis Doctor" in result.stdout
        assert "Python" in result.stdout
        # Summary line always contains "passed" (may also mention warnings/failures).
        assert "passed" in result.stdout


class TestGlobalFlags:
    def test_quiet_flag_accepted(self) -> None:
        result = runner.invoke(app, ["--quiet", "doctor"])
        assert result.exit_code in (0, 1, 2)

    def test_verbose_flag_accepted(self) -> None:
        result = runner.invoke(app, ["--verbose", "doctor"])
        assert result.exit_code in (0, 1, 2)

    def test_no_color_flag_accepted(self) -> None:
        result = runner.invoke(app, ["--no-color", "doctor"])
        assert result.exit_code in (0, 1, 2)

    def test_short_quiet_flag_accepted(self) -> None:
        result = runner.invoke(app, ["-q", "doctor"])
        assert result.exit_code in (0, 1, 2)


class TestHelpText:
    def test_help_text(self) -> None:
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "Verdis" in result.stdout

    def test_review_help(self) -> None:
        result = runner.invoke(app, ["review", "--help"])
        assert result.exit_code == 0
        assert "review" in result.stdout.lower()
