"""Tests for the review CLI command with the VerdisCrew multi-agent system."""

from __future__ import annotations

import signal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from typer.testing import CliRunner

from verdis.cli.main import app
from verdis.models.finding import Finding

runner = CliRunner()


def _make_finding(**overrides: object) -> Finding:
    """Create a minimal valid Finding with optional overrides."""
    defaults = {
        "file_path": "test.py",
        "line_start": 1,
        "line_end": 5,
        "severity": "HIGH",
        "confidence": "Verified",
        "title": "Test finding",
        "description": "A test finding for unit tests",
        "rule_id": "TST001",
        "agent_name": "CTO Advisor",
    }
    defaults.update(overrides)
    return Finding(**defaults)


def _mock_db():
    """Return a dict of patches for all DB components."""
    return {
        "get_engine": patch(
            "verdis.db.engine.get_engine",
            return_value=MagicMock(),
        ),
        "init_db": patch(
            "verdis.db.engine.init_db",
            new_callable=AsyncMock,
        ),
        "get_session_factory": patch(
            "verdis.db.engine.get_session_factory",
            return_value=MagicMock(),
        ),
        "project_repo_save": patch(
            "verdis.db.repos.project_repo.ProjectRepository.save_project",
            new_callable=AsyncMock,
            return_value="proj-1",
        ),
        "session_repo_create": patch(
            "verdis.db.repos.session_repo.SessionRepository.create_session",
            new_callable=AsyncMock,
            return_value="sess-1",
        ),
        "session_repo_complete": patch(
            "verdis.db.repos.session_repo.SessionRepository.complete_session",
            new_callable=AsyncMock,
        ),
        "session_repo_fail": patch(
            "verdis.db.repos.session_repo.SessionRepository.fail_session",
            new_callable=AsyncMock,
        ),
        "findings_store_save": patch(
            "verdis.db.repos.sqlite_store.SQLiteFindingsStore.save_findings",
            new_callable=AsyncMock,
            return_value=1,
        ),
    }


@pytest.fixture
def mock_infra(tmp_path: Path):
    """Fixture that mocks all infrastructure: DB, LLM, prompts, file I/O."""
    # Create a fake prompts dir with at least one file
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "cto_advisor.md").write_text("You are a CTO advisor.")
    (prompts_dir / "secops_advisor.md").write_text("You are a SecOps advisor.")
    (prompts_dir / "qa_advisor.md").write_text("You are a QA advisor.")

    db_patches = _mock_db()
    patches = {
        **{k: v.start() for k, v in db_patches.items()},
        "is_ready": patch(
            "verdis.llm.inference.InferenceEngine.is_ready",
            new_callable=AsyncMock,
            return_value=True,
        ).start(),
        "prompts_dir": patch(
            "verdis.cli.main._get_prompts_dir",
            return_value=prompts_dir,
        ).start(),
    }

    yield patches

    patch.stopall()


class TestReviewSingleFile:
    """Test reviewing a single file with mocked agents."""

    def test_review_single_file_with_mock_agents(self, tmp_path: Path, mock_infra: dict) -> None:
        source = tmp_path / "example.py"
        source.write_text("x = 1\n")

        findings = [_make_finding(file_path=str(source))]

        with patch(
            "verdis.agents.crew.VerdisCrew.analyze",
            new_callable=AsyncMock,
            return_value=findings,
        ) as mock_analyze:
            result = runner.invoke(app, ["review", str(source)])

        assert result.exit_code == 0, result.stdout
        mock_analyze.assert_called_once()


class TestReviewDirectory:
    """Test reviewing a directory with mocked agents."""

    def test_review_directory_with_mock_agents(self, tmp_path: Path, mock_infra: dict) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "a.py").write_text("a = 1\n")
        (src_dir / "b.py").write_text("b = 2\n")

        findings = [_make_finding(file_path="a.py"), _make_finding(file_path="b.py")]

        with patch(
            "verdis.agents.crew.VerdisCrew.analyze",
            new_callable=AsyncMock,
            return_value=findings,
        ):
            result = runner.invoke(app, ["review", str(src_dir)])

        assert result.exit_code == 0, result.stdout
        assert "findings" in result.stdout.lower() or "analyzed" in result.stdout.lower()


class TestAgentSelection:
    """Tests for --single-agent and --agents flag behaviour."""

    def test_review_single_agent_flag(self, tmp_path: Path, mock_infra: dict) -> None:
        source = tmp_path / "single.py"
        source.write_text("x = 1\n")

        with (
            patch(
                "verdis.agents.crew.VerdisCrew.analyze",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "verdis.agents.crew.VerdisCrew.__init__",
                return_value=None,
            ) as mock_init,
        ):
            result = runner.invoke(app, ["review", str(source), "--single-agent"])

        assert result.exit_code == 0, result.stdout
        # VerdisCrew should have been constructed with exactly 1 agent (CTO)
        mock_init.assert_called_once()
        agents_arg = mock_init.call_args[1].get(
            "agents", mock_init.call_args[0][0] if mock_init.call_args[0] else []
        )
        assert len(agents_arg) == 1

    def test_review_agents_flag_filtering(self, tmp_path: Path, mock_infra: dict) -> None:
        source = tmp_path / "filter.py"
        source.write_text("x = 1\n")

        with (
            patch(
                "verdis.agents.crew.VerdisCrew.analyze",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "verdis.agents.crew.VerdisCrew.__init__",
                return_value=None,
            ) as mock_init,
        ):
            result = runner.invoke(app, ["review", str(source), "--agents", "cto,secops"])

        assert result.exit_code == 0, result.stdout
        mock_init.assert_called_once()
        agents_arg = mock_init.call_args[1].get(
            "agents", mock_init.call_args[0][0] if mock_init.call_args[0] else []
        )
        assert len(agents_arg) == 2

    def test_review_invalid_agents_flag(self, tmp_path: Path, mock_infra: dict) -> None:
        source = tmp_path / "bad.py"
        source.write_text("x = 1\n")

        result = runner.invoke(app, ["review", str(source), "--agents", "unknown"])

        assert result.exit_code != 0
        assert "unknown" in result.stdout.lower() or "error" in result.stdout.lower()


class TestOfflineMode:
    """Test that --offline skips the Ollama health check."""

    def test_review_offline_mode_skips_health_check(self, tmp_path: Path, mock_infra: dict) -> None:
        source = tmp_path / "offline.py"
        source.write_text("x = 1\n")

        # Make is_ready fail — if called, it would cause an exit
        mock_infra["is_ready"].return_value = False

        with patch(
            "verdis.agents.crew.VerdisCrew.analyze",
            new_callable=AsyncMock,
            return_value=[],
        ):
            result = runner.invoke(app, ["review", str(source), "--offline"])

        assert result.exit_code == 0, result.stdout
        # is_ready should NOT have been called because --offline was set
        mock_infra["is_ready"].assert_not_called()


class TestOutputFormats:
    """Tests for --output json and --output markdown."""

    def test_review_json_output(self, tmp_path: Path, mock_infra: dict) -> None:
        source = tmp_path / "target.py"
        source.write_text("x = 1\n")
        out_file = tmp_path / "output.json"

        findings = [_make_finding(file_path=str(source))]

        with (
            patch(
                "verdis.agents.crew.VerdisCrew.analyze",
                new_callable=AsyncMock,
                return_value=findings,
            ),
            patch(
                "verdis.output.json_writer.write_findings_json",
                return_value=out_file,
            ) as mock_write,
        ):
            result = runner.invoke(
                app,
                [
                    "review",
                    str(source),
                    "--output",
                    "json",
                    "--output-file",
                    str(out_file),
                ],
            )

        assert result.exit_code == 0, result.stdout
        mock_write.assert_called_once()
        # Verify the findings list was passed
        written_findings = mock_write.call_args[0][0]
        assert len(written_findings) == 1

    def test_review_markdown_output(self, tmp_path: Path, mock_infra: dict) -> None:
        source = tmp_path / "target.py"
        source.write_text("x = 1\n")
        out_file = tmp_path / "report.md"

        findings = [_make_finding(file_path=str(source))]

        with (
            patch(
                "verdis.agents.crew.VerdisCrew.analyze",
                new_callable=AsyncMock,
                return_value=findings,
            ),
            patch(
                "verdis.output.markdown_writer.write_findings_markdown",
                return_value=out_file,
            ) as mock_write,
        ):
            result = runner.invoke(
                app,
                [
                    "review",
                    str(source),
                    "--output",
                    "markdown",
                    "--output-file",
                    str(out_file),
                ],
            )

        assert result.exit_code == 0, result.stdout
        mock_write.assert_called_once()
        written_findings = mock_write.call_args[0][0]
        assert len(written_findings) == 1


class TestEdgeCases:
    """Tests for no-files and cancel scenarios."""

    def test_review_no_files_found(self, tmp_path: Path, mock_infra: dict) -> None:
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        with patch(
            "verdis.utils.file_handler.read_directory",
            return_value=[],
        ):
            result = runner.invoke(app, ["review", str(empty_dir)])

        # Should exit gracefully (code 0) with a message
        assert result.exit_code == 0
        assert "no supported" in result.stdout.lower()

    def test_review_cancel_signal(self) -> None:
        """Verify that SIGINT sets _cancel_requested at module level."""
        import verdis.cli.main as cli_mod

        # Reset to known state
        cli_mod._cancel_requested = False

        # Simulate SIGINT by invoking the handler directly
        cli_mod._handle_sigint(signal.SIGINT, None)

        assert cli_mod._cancel_requested is True

        # Clean up
        cli_mod._cancel_requested = False
