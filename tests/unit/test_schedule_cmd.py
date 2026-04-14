"""Tests for verdis schedule CLI commands."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from typer.testing import CliRunner

from verdis.cli.main import app

runner = CliRunner()


def _make_mock_scheduler(jobs: list | None = None) -> MagicMock:
    """Create a mock VerdisScheduler with sensible defaults."""
    scheduler = MagicMock()
    scheduler.start = AsyncMock()
    scheduler.shutdown = AsyncMock()
    scheduler.add_cron_job = MagicMock(return_value="cron-abc123")
    scheduler.add_idle_job = MagicMock(return_value="idle-def456")
    scheduler.list_jobs = MagicMock(return_value=jobs or [])
    scheduler.remove_job = MagicMock(return_value=True)
    return scheduler


class TestScheduleAdd:
    """Tests for `verdis schedule add`."""

    @patch("verdis.cli.schedule.VerdisScheduler", autospec=False)
    def test_add_cron_job(self, mock_cls: MagicMock, tmp_path):
        mock_sched = _make_mock_scheduler()
        mock_cls.return_value = mock_sched

        result = runner.invoke(app, ["schedule", "add", str(tmp_path), "--cron", "0 2 * * *"])
        assert result.exit_code == 0, result.output
        mock_sched.add_cron_job.assert_called_once_with("0 2 * * *", str(tmp_path))
        assert "cron-abc123" in result.output

    @patch("verdis.cli.schedule.VerdisScheduler", autospec=False)
    def test_add_idle_job(self, mock_cls: MagicMock, tmp_path):
        mock_sched = _make_mock_scheduler()
        mock_cls.return_value = mock_sched

        result = runner.invoke(app, ["schedule", "add", "--on-idle", str(tmp_path)])
        assert result.exit_code == 0, result.output
        mock_sched.add_idle_job.assert_called_once_with(str(tmp_path))
        assert "idle-def456" in result.output

    def test_add_missing_cron_and_idle(self, tmp_path):
        """Must provide either --cron or --on-idle."""
        result = runner.invoke(app, ["schedule", "add", str(tmp_path)])
        assert result.exit_code == 1

    def test_add_both_cron_and_idle(self, tmp_path):
        """Cannot specify both --cron and --on-idle."""
        result = runner.invoke(
            app, ["schedule", "add", str(tmp_path), "--on-idle", "--cron", "0 2 * * *"]
        )
        assert result.exit_code == 1

    def test_add_nonexistent_path(self):
        result = runner.invoke(app, ["schedule", "add", "/no/such/path", "--cron", "0 2 * * *"])
        assert result.exit_code == 1
        assert "does not exist" in result.output


class TestScheduleList:
    """Tests for `verdis schedule list`."""

    @patch("verdis.cli.schedule.VerdisScheduler", autospec=False)
    def test_list_shows_table(self, mock_cls: MagicMock):
        mock_sched = _make_mock_scheduler(
            jobs=[
                {
                    "id": "cron-aaa111",
                    "name": "_run_cron_analysis",
                    "trigger": "cron[hour='2', minute='0']",
                    "next_run_time": "2026-04-11T02:00:00",
                    "max_instances": 1,
                    "coalesce": True,
                    "misfire_grace_time": 1800,
                },
                {
                    "id": "idle-bbb222",
                    "name": "_idle_job_wrapper",
                    "trigger": "interval[0:00:30]",
                    "next_run_time": None,
                    "max_instances": 1,
                    "coalesce": True,
                    "misfire_grace_time": 1800,
                },
            ]
        )
        mock_cls.return_value = mock_sched

        result = runner.invoke(app, ["schedule", "list"])
        assert result.exit_code == 0, result.output
        assert "cron-aaa111" in result.output
        assert "idle-bbb222" in result.output
        assert "cron" in result.output
        assert "idle" in result.output

    @patch("verdis.cli.schedule.VerdisScheduler", autospec=False)
    def test_list_empty(self, mock_cls: MagicMock):
        mock_sched = _make_mock_scheduler(jobs=[])
        mock_cls.return_value = mock_sched

        result = runner.invoke(app, ["schedule", "list"])
        assert result.exit_code == 0
        assert "No scheduled jobs" in result.output


class TestScheduleRemove:
    """Tests for `verdis schedule remove`."""

    @patch("verdis.cli.schedule.VerdisScheduler", autospec=False)
    def test_remove_success(self, mock_cls: MagicMock):
        mock_sched = _make_mock_scheduler()
        mock_sched.remove_job.return_value = True
        mock_cls.return_value = mock_sched

        result = runner.invoke(app, ["schedule", "remove", "cron-abc123"])
        assert result.exit_code == 0, result.output
        mock_sched.remove_job.assert_called_once_with("cron-abc123")
        assert "Job removed" in result.output

    @patch("verdis.cli.schedule.VerdisScheduler", autospec=False)
    def test_remove_not_found(self, mock_cls: MagicMock):
        mock_sched = _make_mock_scheduler()
        mock_sched.remove_job.return_value = False
        mock_cls.return_value = mock_sched

        result = runner.invoke(app, ["schedule", "remove", "nonexistent-id"])
        assert result.exit_code == 1
        assert "not found" in result.output.lower()
