"""Output format tests for CLI commands (schedule, models, stats).

Verifies Rich table output contains expected content without relying
on exact snapshot matching (which conflicts with trailing-whitespace
pre-commit hooks).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from io import StringIO
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from rich.console import Console

# ---------------------------------------------------------------------------
# schedule list output
# ---------------------------------------------------------------------------


class TestScheduleListOutput:
    """Verify ``verdis schedule list`` output format."""

    async def test_schedule_list_no_jobs(self) -> None:
        """Empty job list displays a 'no jobs' message."""
        buf = StringIO()
        console = Console(file=buf, width=120, force_terminal=True, color_system=None)

        mock_scheduler = MagicMock()
        mock_scheduler.list_jobs.return_value = []
        mock_scheduler.shutdown = AsyncMock()

        with (
            patch(
                "verdis.cli.schedule._get_scheduler",
                new_callable=AsyncMock,
                return_value=mock_scheduler,
            ),
            patch("verdis.cli.schedule.console", console),
        ):
            from verdis.cli.schedule import _list_jobs

            await _list_jobs()

        output = buf.getvalue()
        assert "No scheduled jobs" in output

    async def test_schedule_list_with_jobs(self) -> None:
        """Job list table contains expected columns and data."""
        buf = StringIO()
        console = Console(file=buf, width=120, force_terminal=True, color_system=None)

        mock_scheduler = MagicMock()
        mock_scheduler.list_jobs.return_value = [
            {
                "id": "cron-abc123def456",
                "name": "_run_cron_analysis",
                "trigger": "cron[hour='2', minute='0']",
                "next_run_time": "2026-04-11T02:00:00+00:00",
                "max_instances": 1,
                "coalesce": True,
                "misfire_grace_time": 1800,
            },
            {
                "id": "idle-789abc000111",
                "name": "_idle_job_wrapper",
                "trigger": "interval[0:00:30]",
                "next_run_time": None,
                "max_instances": 1,
                "coalesce": True,
                "misfire_grace_time": 1800,
            },
        ]
        mock_scheduler.shutdown = AsyncMock()

        with (
            patch(
                "verdis.cli.schedule._get_scheduler",
                new_callable=AsyncMock,
                return_value=mock_scheduler,
            ),
            patch("verdis.cli.schedule.console", console),
        ):
            from verdis.cli.schedule import _list_jobs

            await _list_jobs()

        output = buf.getvalue()
        # Verify table headers
        assert "ID" in output
        assert "Type" in output
        assert "Next Run" in output
        # Verify job data
        assert "cron-abc123def456" in output
        assert "idle-789abc000111" in output
        assert "cron" in output.lower()
        assert "idle" in output.lower()


# ---------------------------------------------------------------------------
# models list output
# ---------------------------------------------------------------------------


@dataclass
class _FakeModelInfo:
    """Minimal stand-in for OllamaClient.ModelInfo."""

    name: str
    size: int
    digest: str = "sha256:abc123"
    modified_at: str = "2026-01-15T10:00:00Z"
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def size_gb(self) -> float:
        return self.size / (1024**3)


class TestModelsListOutput:
    """Verify ``verdis models list`` output format."""

    async def test_models_list_output(self) -> None:
        """Model list table contains model names and sizes."""
        buf = StringIO()
        console = Console(file=buf, width=120, force_terminal=True, color_system=None)

        fake_models = [
            _FakeModelInfo(name="qwen2.5-coder:14b", size=8_000_000_000),
            _FakeModelInfo(name="qwen3:4b", size=2_500_000_000),
        ]

        mock_client = AsyncMock()
        mock_client.list_models.return_value = fake_models
        mock_client.close = AsyncMock()

        with (
            patch("verdis.cli.models.OllamaClient", return_value=mock_client),
            patch("verdis.cli.models.console", console),
        ):
            from verdis.cli.models import _list_models

            await _list_models()

        output = buf.getvalue()
        assert "qwen2.5-coder:14b" in output
        assert "qwen3:4b" in output

    async def test_models_list_empty(self) -> None:
        """Empty model list displays a warning."""
        buf = StringIO()
        console = Console(file=buf, width=120, force_terminal=True, color_system=None)

        mock_client = AsyncMock()
        mock_client.list_models.return_value = []
        mock_client.close = AsyncMock()

        with (
            patch("verdis.cli.models.OllamaClient", return_value=mock_client),
            patch("verdis.cli.models.console", console),
        ):
            from verdis.cli.models import _list_models

            await _list_models()

        output = buf.getvalue()
        assert "no model" in output.lower() or "No models" in output


# ---------------------------------------------------------------------------
# stats output
# ---------------------------------------------------------------------------


class TestStatsOutput:
    """Verify ``verdis stats`` output format."""

    async def test_stats_output_empty_db(self) -> None:
        """Stats with empty database shows zero counts."""
        buf = StringIO()
        console = Console(file=buf, width=120, force_terminal=True, color_system=None)

        mock_engine = AsyncMock()
        mock_engine.dispose = AsyncMock()

        mock_session = AsyncMock()
        mock_scalar_result = MagicMock()
        mock_scalar_result.scalar.return_value = 0
        mock_session.execute.return_value = mock_scalar_result
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        mock_factory = MagicMock(return_value=mock_session)

        from pathlib import Path

        mock_db_path = MagicMock(spec=Path)
        mock_db_path.exists.return_value = False

        mock_logs_dir = MagicMock(spec=Path)
        mock_logs_dir.exists.return_value = False

        with (
            patch("verdis.db.engine.get_engine", return_value=mock_engine),
            patch("verdis.db.engine.init_db", new_callable=AsyncMock),
            patch("verdis.db.engine.get_session_factory", return_value=mock_factory),
            patch("verdis.cli.stats.console", console),
            patch("verdis.cli.stats.DEFAULT_DB_PATH", mock_db_path),
            patch("verdis.cli.stats.Path") as mock_path_cls,
        ):
            mock_home = MagicMock()
            mock_verdis_dir = MagicMock()
            mock_verdis_dir.__truediv__ = MagicMock(return_value=mock_logs_dir)
            mock_home.__truediv__ = MagicMock(return_value=mock_verdis_dir)
            mock_path_cls.home.return_value = mock_home

            from verdis.cli.stats import _show_stats

            await _show_stats()

        output = buf.getvalue()
        assert "0" in output
