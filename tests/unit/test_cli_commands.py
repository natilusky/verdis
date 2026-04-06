"""Tests for CLI commands."""

from __future__ import annotations

from typer.testing import CliRunner

from verdis.cli.main import app

runner = CliRunner()


class TestVersionCommand:
    def test_version_flag(self) -> None:
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "Verdis" in result.stdout
        assert "0.0.0" in result.stdout

    def test_short_version_flag(self) -> None:
        result = runner.invoke(app, ["-V"])
        assert result.exit_code == 0
        assert "0.0.0" in result.stdout


class TestDoctorCommand:
    def test_doctor_runs(self) -> None:
        result = runner.invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "Verdis Doctor" in result.stdout
        assert "Python" in result.stdout
        assert "All checks passed" in result.stdout


class TestHelpText:
    def test_help_text(self) -> None:
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "Verdis" in result.stdout

    def test_review_help(self) -> None:
        result = runner.invoke(app, ["review", "--help"])
        assert result.exit_code == 0
        assert "review" in result.stdout.lower()
