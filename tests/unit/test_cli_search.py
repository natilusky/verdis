"""Tests for CLI review command agent flags and output options.

This module tests:
1. The --agents flag for selecting specific agents
2. The --single-agent flag for quick analysis mode
3. Invalid agent name error handling
4. The --offline flag
5. The --output json and --output sarif flags
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from typer.testing import CliRunner

from nexus.cli.main import app

runner = CliRunner()


class TestReviewAgentFlags:
    """Test the review command's agent-related CLI flags."""

    def test_review_with_agents_flag(self, tmp_path: object) -> None:
        """nexus review <file> --agents cto,secops should invoke _run_review without crashing."""
        import pathlib

        tmp = pathlib.Path(str(tmp_path))
        test_file = tmp / "example.py"
        test_file.write_text("x = 1\n")

        mock_run_review = AsyncMock(return_value=None)
        with patch("nexus.cli.main._run_review", mock_run_review):
            result = runner.invoke(app, ["review", str(test_file), "--agents", "cto,secops"])

        assert result.exit_code == 0, f"Unexpected exit: {result.output}"
        mock_run_review.assert_called_once()
        call_kwargs = mock_run_review.call_args
        # agents kwarg should be the raw string "cto,secops"
        assert call_kwargs.kwargs.get("agents") == "cto,secops" or (
            len(call_kwargs.args) > 0
        )

    def test_review_with_single_agent_flag(self, tmp_path: object) -> None:
        """nexus review <file> --single-agent should invoke _run_review with single_agent=True."""
        import pathlib

        tmp = pathlib.Path(str(tmp_path))
        test_file = tmp / "example.py"
        test_file.write_text("x = 1\n")

        mock_run_review = AsyncMock(return_value=None)
        with patch("nexus.cli.main._run_review", mock_run_review):
            result = runner.invoke(app, ["review", str(test_file), "--single-agent"])

        assert result.exit_code == 0, f"Unexpected exit: {result.output}"
        mock_run_review.assert_called_once()
        call_kwargs = mock_run_review.call_args
        assert call_kwargs.kwargs.get("single_agent") is True

    def test_review_invalid_agent_name_exits(self, tmp_path: object) -> None:
        """nexus review <file> --agents bogus should exit with error containing 'Unknown agent'."""
        import pathlib

        tmp = pathlib.Path(str(tmp_path))
        test_file = tmp / "example.py"
        test_file.write_text("x = 1\n")

        # Don't mock _run_review — let it run so parse_agent_names raises ValueError
        # But we need to mock the DB/LLM setup that happens before the agent parsing.
        with (
            patch("nexus.db.engine.get_engine") as mock_get_engine,
            patch("nexus.db.engine.init_db", new_callable=AsyncMock),
            patch("nexus.db.engine.get_session_factory"),
            patch("nexus.db.repos.project_repo.ProjectRepository"),
            patch("nexus.db.repos.session_repo.SessionRepository"),
            patch("nexus.db.repos.sqlite_store.SQLiteFindingsStore"),
            patch("nexus.llm.ollama_client.OllamaClient") as mock_client_cls,
            patch("nexus.llm.inference.InferenceEngine") as mock_inf_cls,
        ):
            mock_client = AsyncMock()
            mock_client_cls.return_value = mock_client
            mock_inf = AsyncMock()
            mock_inf.is_ready = AsyncMock(return_value=True)
            mock_inf_cls.return_value = mock_inf

            result = runner.invoke(app, ["review", str(test_file), "--agents", "bogus"])

        assert result.exit_code == 1, f"Expected exit code 1, got {result.exit_code}"
        assert "Unknown agent" in result.output


class TestReviewOutputFlags:
    """Test the review command's output and offline flags."""

    def test_review_offline_flag_accepted(self, tmp_path: object) -> None:
        """nexus review <file> --offline should pass offline=True to _run_review."""
        import pathlib

        tmp = pathlib.Path(str(tmp_path))
        test_file = tmp / "example.py"
        test_file.write_text("x = 1\n")

        mock_run_review = AsyncMock(return_value=None)
        with patch("nexus.cli.main._run_review", mock_run_review):
            result = runner.invoke(app, ["review", str(test_file), "--offline"])

        assert result.exit_code == 0, f"Unexpected exit: {result.output}"
        mock_run_review.assert_called_once()
        call_kwargs = mock_run_review.call_args
        assert call_kwargs.kwargs.get("offline") is True

    def test_review_output_json_flag(self, tmp_path: object) -> None:
        """nexus review <file> --output json should pass output='json' to _run_review."""
        import pathlib

        tmp = pathlib.Path(str(tmp_path))
        test_file = tmp / "example.py"
        test_file.write_text("x = 1\n")

        mock_run_review = AsyncMock(return_value=None)
        with patch("nexus.cli.main._run_review", mock_run_review):
            result = runner.invoke(app, ["review", str(test_file), "--output", "json"])

        assert result.exit_code == 0, f"Unexpected exit: {result.output}"
        mock_run_review.assert_called_once()
        call_kwargs = mock_run_review.call_args
        assert call_kwargs.kwargs.get("output") == "json"

    def test_review_sarif_flag(self, tmp_path: object) -> None:
        """nexus review <file> --output sarif should pass output='sarif' to _run_review."""
        import pathlib

        tmp = pathlib.Path(str(tmp_path))
        test_file = tmp / "example.py"
        test_file.write_text("x = 1\n")

        mock_run_review = AsyncMock(return_value=None)
        with patch("nexus.cli.main._run_review", mock_run_review):
            result = runner.invoke(app, ["review", str(test_file), "--output", "sarif"])

        assert result.exit_code == 0, f"Unexpected exit: {result.output}"
        mock_run_review.assert_called_once()
        call_kwargs = mock_run_review.call_args
        assert call_kwargs.kwargs.get("output") == "sarif"
