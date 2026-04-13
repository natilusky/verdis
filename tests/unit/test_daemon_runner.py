"""Tests for DaemonRunner — background daemon lifecycle."""

from __future__ import annotations

import asyncio
import os
import stat
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from verdis.scheduler.runner import DaemonRunner

if TYPE_CHECKING:
    from pathlib import Path


# ---------------------------------------------------------------------------
# Initialisation
# ---------------------------------------------------------------------------


class TestDaemonRunnerInit:
    """Test DaemonRunner initialises with correct defaults."""

    def test_defaults(self) -> None:
        runner = DaemonRunner()
        assert runner._db_path == DaemonRunner()._db_path
        assert runner._enable_caffeinate is True
        assert runner._scheduler is None
        assert runner._caffeinate_proc is None
        assert runner._shutdown_event is None

    def test_custom_paths(self, tmp_path: Path) -> None:
        db = tmp_path / "custom.db"
        vdir = tmp_path / "custom_dir"
        runner = DaemonRunner(db_path=db, verdis_dir=vdir, enable_caffeinate=False)
        assert runner._db_path == db
        assert runner._verdis_dir == vdir
        assert runner._enable_caffeinate is False


# ---------------------------------------------------------------------------
# _ensure_directory
# ---------------------------------------------------------------------------


class TestEnsureDirectory:
    """Test _ensure_directory creates dirs with correct permissions."""

    def test_creates_with_0o700(self, tmp_path: Path) -> None:
        target = tmp_path / "new_dir"
        DaemonRunner._ensure_directory(target)
        assert target.is_dir()
        mode = stat.S_IMODE(target.stat().st_mode)
        assert mode == 0o700

    def test_existing_dir_permissions_updated(self, tmp_path: Path) -> None:
        target = tmp_path / "existing"
        target.mkdir(mode=0o755)
        DaemonRunner._ensure_directory(target)
        mode = stat.S_IMODE(target.stat().st_mode)
        assert mode == 0o700

    def test_custom_mode(self, tmp_path: Path) -> None:
        target = tmp_path / "custom_mode"
        DaemonRunner._ensure_directory(target, mode=0o750)
        mode = stat.S_IMODE(target.stat().st_mode)
        assert mode == 0o750


# ---------------------------------------------------------------------------
# _secure_db_files
# ---------------------------------------------------------------------------


class TestSecureDbFiles:
    """Test _secure_db_files sets 0o600 on db, WAL, and SHM files."""

    def test_secures_existing_files(self, tmp_path: Path) -> None:
        db = tmp_path / "verdis.db"
        wal = tmp_path / "verdis.db-wal"
        shm = tmp_path / "verdis.db-shm"
        for f in (db, wal, shm):
            f.touch()
            f.chmod(0o644)

        DaemonRunner._secure_db_files(db)

        for f in (db, wal, shm):
            mode = stat.S_IMODE(f.stat().st_mode)
            assert mode == 0o600, f"Expected 0o600 on {f.name}, got {oct(mode)}"

    def test_ignores_missing_wal_shm(self, tmp_path: Path) -> None:
        db = tmp_path / "verdis.db"
        db.touch()
        db.chmod(0o644)

        # Should not raise even if WAL/SHM do not exist
        DaemonRunner._secure_db_files(db)
        mode = stat.S_IMODE(db.stat().st_mode)
        assert mode == 0o600

    def test_custom_mode(self, tmp_path: Path) -> None:
        db = tmp_path / "verdis.db"
        db.touch()
        DaemonRunner._secure_db_files(db, mode=0o640)
        mode = stat.S_IMODE(db.stat().st_mode)
        assert mode == 0o640


# ---------------------------------------------------------------------------
# _handle_shutdown
# ---------------------------------------------------------------------------


class TestHandleShutdown:
    """Test _handle_shutdown sets the shutdown event."""

    def test_sets_event(self) -> None:
        runner = DaemonRunner()
        runner._shutdown_event = asyncio.Event()
        assert not runner._shutdown_event.is_set()
        runner._handle_shutdown()
        assert runner._shutdown_event.is_set()

    def test_no_event_is_safe(self) -> None:
        runner = DaemonRunner()
        # Should not raise when _shutdown_event is None
        runner._handle_shutdown()


# ---------------------------------------------------------------------------
# Caffeinate lifecycle
# ---------------------------------------------------------------------------


class TestCaffeinateLifecycle:
    """Test caffeinate spawn and cleanup."""

    @patch("verdis.scheduler.runner.subprocess.Popen")
    def test_start_caffeinate_args(self, mock_popen: MagicMock) -> None:
        mock_proc = MagicMock()
        mock_popen.return_value = mock_proc

        runner = DaemonRunner(enable_caffeinate=True)
        runner._start_caffeinate()

        mock_popen.assert_called_once_with(
            ["caffeinate", "-i", "-w", str(os.getpid())],
            stdout=-3,  # subprocess.DEVNULL
            stderr=-3,
        )
        assert runner._caffeinate_proc is mock_proc

    @patch("verdis.scheduler.runner.subprocess.Popen")
    def test_stop_caffeinate(self, mock_popen: MagicMock) -> None:
        mock_proc = MagicMock()
        mock_popen.return_value = mock_proc

        runner = DaemonRunner(enable_caffeinate=True)
        runner._start_caffeinate()
        runner._stop_caffeinate()

        mock_proc.terminate.assert_called_once()
        mock_proc.wait.assert_called_once_with(timeout=5)
        assert runner._caffeinate_proc is None

    def test_caffeinate_disabled(self) -> None:
        runner = DaemonRunner(enable_caffeinate=False)
        runner._start_caffeinate()
        assert runner._caffeinate_proc is None

    @patch("verdis.scheduler.runner.subprocess.Popen")
    def test_caffeinate_not_found(self, mock_popen: MagicMock) -> None:
        mock_popen.side_effect = FileNotFoundError
        runner = DaemonRunner(enable_caffeinate=True)
        runner._start_caffeinate()  # should not raise
        assert runner._caffeinate_proc is None


# ---------------------------------------------------------------------------
# run() — integration-style with mocks
# ---------------------------------------------------------------------------


class TestRunLifecycle:
    """Test the full run() lifecycle with mocked scheduler."""

    @pytest.mark.asyncio()
    async def test_run_starts_scheduler_and_waits(self, tmp_path: Path) -> None:
        db_path = tmp_path / "verdis.db"
        db_path.touch()
        verdis_dir = tmp_path / ".verdis"

        runner = DaemonRunner(
            db_path=db_path,
            verdis_dir=verdis_dir,
            enable_caffeinate=False,
            enable_tracing=False,
        )

        mock_scheduler = MagicMock()
        mock_scheduler.start = AsyncMock()
        mock_scheduler.shutdown = AsyncMock()

        with (
            patch(
                "verdis.scheduler.runner.VerdisScheduler",
                return_value=mock_scheduler,
            ),
            patch("verdis.scheduler.runner.configure_structlog"),
        ):
            # Set the shutdown event immediately after scheduler starts
            original_start = mock_scheduler.start

            async def start_then_signal() -> None:
                await original_start()
                # Give the event loop a tick then signal shutdown
                runner._handle_shutdown()

            mock_scheduler.start = AsyncMock(side_effect=start_then_signal)

            await runner.run()

        mock_scheduler.start.assert_awaited_once()
        mock_scheduler.shutdown.assert_awaited_once_with(wait=True)
        assert verdis_dir.is_dir()

    @pytest.mark.asyncio()
    async def test_run_cleans_up_caffeinate_on_shutdown(self, tmp_path: Path) -> None:
        db_path = tmp_path / "verdis.db"
        db_path.touch()
        verdis_dir = tmp_path / ".verdis"

        runner = DaemonRunner(
            db_path=db_path,
            verdis_dir=verdis_dir,
            enable_caffeinate=True,
            enable_tracing=False,
        )

        mock_scheduler = MagicMock()
        mock_scheduler.start = AsyncMock()
        mock_scheduler.shutdown = AsyncMock()

        mock_proc = MagicMock()

        with (
            patch(
                "verdis.scheduler.runner.VerdisScheduler",
                return_value=mock_scheduler,
            ),
            patch("verdis.scheduler.runner.configure_structlog"),
            patch(
                "verdis.scheduler.runner.subprocess.Popen",
                return_value=mock_proc,
            ),
        ):

            async def start_then_signal() -> None:
                await AsyncMock()()
                runner._handle_shutdown()

            mock_scheduler.start = AsyncMock(side_effect=start_then_signal)

            await runner.run()

        # Caffeinate should have been terminated in finally
        mock_proc.terminate.assert_called_once()
        mock_proc.wait.assert_called_once_with(timeout=5)

    @pytest.mark.asyncio()
    async def test_run_cleans_up_on_scheduler_error(self, tmp_path: Path) -> None:
        db_path = tmp_path / "verdis.db"
        db_path.touch()
        verdis_dir = tmp_path / ".verdis"

        runner = DaemonRunner(
            db_path=db_path,
            verdis_dir=verdis_dir,
            enable_caffeinate=False,
            enable_tracing=False,
        )

        mock_scheduler = MagicMock()
        mock_scheduler.start = AsyncMock(side_effect=RuntimeError("scheduler boom"))
        mock_scheduler.shutdown = AsyncMock()

        with (
            patch(
                "verdis.scheduler.runner.VerdisScheduler",
                return_value=mock_scheduler,
            ),
            patch("verdis.scheduler.runner.configure_structlog"),
            pytest.raises(RuntimeError, match="scheduler boom"),
        ):
            await runner.run()

        # Shutdown should still be called in finally
        mock_scheduler.shutdown.assert_awaited_once_with(wait=True)
