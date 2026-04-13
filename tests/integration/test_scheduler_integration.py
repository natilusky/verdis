"""Integration test: schedule -> simulate idle -> verify idle job wrapper runs analysis."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from verdis.scheduler.idle import CpuSnapshot, FakeIdleBackend, IdleGuard, IdleGuardConfig
from verdis.scheduler.scheduler import VerdisScheduler, _idle_job_wrapper

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.integration()
class TestSchedulerIdleIntegration:
    """Integration: schedule an idle job, simulate idle, verify analysis fires."""

    async def test_idle_job_wrapper_runs_when_idle(self, tmp_path: Path) -> None:
        """_idle_job_wrapper calls _run_idle_analysis when guard says idle."""
        backend = FakeIdleBackend(idle_seconds=600.0)
        config = IdleGuardConfig(
            idle_timeout=300.0,
            cpu_threshold=50.0,
        )
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=lambda: 0,
            low_power_fn=lambda: False,
            screen_lock_fn=lambda: False,
            cpu_fn=lambda: CpuSnapshot(per_core=(5.0,), max_core=5.0, avg_cpu=5.0),
        )

        with patch("verdis.scheduler.scheduler._run_idle_analysis") as mock_analysis:
            await _idle_job_wrapper(
                project_path=str(tmp_path),
                idle_guard=guard,
            )

        mock_analysis.assert_called_once_with(project_path=str(tmp_path))

    async def test_idle_job_wrapper_skips_when_not_idle(self, tmp_path: Path) -> None:
        """_idle_job_wrapper does NOT call analysis when user is active."""
        backend = FakeIdleBackend(idle_seconds=10.0)  # below threshold
        config = IdleGuardConfig(
            idle_timeout=300.0,
            cpu_threshold=50.0,
        )
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=lambda: 0,
            low_power_fn=lambda: False,
            screen_lock_fn=lambda: False,
            cpu_fn=lambda: CpuSnapshot(per_core=(5.0,), max_core=5.0, avg_cpu=5.0),
        )

        with patch("verdis.scheduler.scheduler._run_idle_analysis") as mock_analysis:
            await _idle_job_wrapper(
                project_path=str(tmp_path),
                idle_guard=guard,
            )

        mock_analysis.assert_not_called()

    async def test_scheduler_add_and_list_idle_job(self, tmp_path: Path) -> None:
        """VerdisScheduler can add an idle job and list it back.

        Uses the default idle guard (with module-level functions) so that
        APScheduler can serialise the job to its SQLite store.
        """
        db_path = tmp_path / "test_scheduler.db"
        scheduler = VerdisScheduler(db_path=db_path)
        await scheduler.start()

        try:
            job_id = scheduler.add_idle_job(str(tmp_path))
            assert job_id.startswith("idle-")

            jobs = scheduler.list_jobs()
            assert len(jobs) == 1
            assert jobs[0]["id"] == job_id
        finally:
            await scheduler.shutdown(wait=False)

    async def test_scheduler_add_and_list_cron_job(self, tmp_path: Path) -> None:
        """VerdisScheduler can add a cron job and list it."""
        db_path = tmp_path / "test_scheduler.db"
        scheduler = VerdisScheduler(db_path=db_path)
        await scheduler.start()

        try:
            job_id = scheduler.add_cron_job("0 2 * * *", str(tmp_path))
            assert job_id.startswith("cron-")

            jobs = scheduler.list_jobs()
            assert len(jobs) == 1
            assert jobs[0]["id"] == job_id
        finally:
            await scheduler.shutdown(wait=False)

    async def test_scheduler_remove_job(self, tmp_path: Path) -> None:
        """VerdisScheduler can remove a job by ID."""
        db_path = tmp_path / "test_scheduler.db"
        scheduler = VerdisScheduler(db_path=db_path)
        await scheduler.start()

        try:
            job_id = scheduler.add_cron_job("30 3 * * *", str(tmp_path))
            assert scheduler.remove_job(job_id) is True
            assert scheduler.list_jobs() == []
            # Removing again returns False
            assert scheduler.remove_job(job_id) is False
        finally:
            await scheduler.shutdown(wait=False)

    async def test_idle_to_active_transition(self, tmp_path: Path) -> None:
        """Simulates user going from idle to active mid-run."""
        backend = FakeIdleBackend(idle_seconds=600.0)
        config = IdleGuardConfig(idle_timeout=300.0, cpu_threshold=50.0)
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=lambda: 0,
            low_power_fn=lambda: False,
            screen_lock_fn=lambda: False,
            cpu_fn=lambda: CpuSnapshot(per_core=(5.0,), max_core=5.0, avg_cpu=5.0),
        )

        # First call: user idle -> analysis runs
        with patch("verdis.scheduler.scheduler._run_idle_analysis") as mock_analysis:
            await _idle_job_wrapper(project_path=str(tmp_path), idle_guard=guard)
            mock_analysis.assert_called_once()

        # User returns — set idle seconds below threshold
        backend.idle_seconds = 10.0

        # Second call: user active -> analysis skipped
        with patch("verdis.scheduler.scheduler._run_idle_analysis") as mock_analysis:
            await _idle_job_wrapper(project_path=str(tmp_path), idle_guard=guard)
            mock_analysis.assert_not_called()

    async def test_high_cpu_blocks_idle_job(self, tmp_path: Path) -> None:
        """Even when user is idle, high CPU should block analysis."""
        backend = FakeIdleBackend(idle_seconds=600.0)
        config = IdleGuardConfig(idle_timeout=300.0, cpu_threshold=20.0)
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=lambda: 0,
            low_power_fn=lambda: False,
            screen_lock_fn=lambda: False,
            cpu_fn=lambda: CpuSnapshot(per_core=(80.0,), max_core=80.0, avg_cpu=80.0),
        )

        with patch("verdis.scheduler.scheduler._run_idle_analysis") as mock_analysis:
            await _idle_job_wrapper(project_path=str(tmp_path), idle_guard=guard)
            mock_analysis.assert_not_called()
