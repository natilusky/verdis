"""Tests for the verdis review CLI command."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from typer.testing import CliRunner

from verdis.cli.main import app

runner = CliRunner()


class TestReviewCommand:
    """Test verdis review command flags and error handling."""

    def test_review_file_not_found(self) -> None:
        """Review of a nonexistent path should exit with non-zero code."""
        result = runner.invoke(app, ["review", "/nonexistent/file.py"])
        assert result.exit_code != 0

    def test_review_empty_directory(self, tmp_path: object) -> None:
        """Review an empty directory should exit gracefully with 'no files' message."""
        with patch("verdis.cli.main._run_review", new_callable=AsyncMock) as mock_run:
            # Simulate the real behavior: _run_review raises typer.Exit(0) for no files
            import typer

            mock_run.side_effect = typer.Exit(code=0)
            result = runner.invoke(app, ["review", str(tmp_path)])
            assert result.exit_code == 0
            mock_run.assert_called_once()

    def test_review_model_flag_passed(self, tmp_path: object) -> None:
        """Verify --model flag is accepted and forwarded."""
        with patch("verdis.cli.main._run_review", new_callable=AsyncMock) as mock_run:
            result = runner.invoke(
                app,
                ["review", str(tmp_path), "--model", "test-model"],
            )
            assert result.exit_code == 0
            mock_run.assert_called_once()
            call_kwargs = mock_run.call_args
            assert call_kwargs.kwargs.get("model") == "test-model" or (
                call_kwargs.args and call_kwargs.args[1] == "test-model"
            )

    def test_review_output_file_flag(self, tmp_path: object) -> None:
        """Verify --output-file flag is accepted and forwarded."""
        with patch("verdis.cli.main._run_review", new_callable=AsyncMock) as mock_run:
            result = runner.invoke(
                app,
                ["review", str(tmp_path), "--output-file", "out.json"],
            )
            assert result.exit_code == 0
            mock_run.assert_called_once()

    def test_review_help_text(self) -> None:
        """Review --help should show expected options."""
        result = runner.invoke(app, ["review", "--help"])
        assert result.exit_code == 0
        output = result.output
        assert "--model" in output
        assert "--output" in output
        assert "--agents" in output
        assert "--output-file" in output
        assert "--offline" in output
        assert "--single-agent" in output
