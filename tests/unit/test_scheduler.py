"""Tests for VerdisScheduler — APScheduler v3 wrapper."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from verdis.scheduler.idle import FakeIdleBackend, IdleGuard, IdleGuardConfig
from verdis.scheduler.scheduler import _MISFIRE_GRACE_TIME, VerdisScheduler

if TYPE_CHECKING:
    from pathlib import Path

# Dummy project paths used only as opaque string identifiers in tests.
_PROJECT = "/var/verdis/project"  # noqa: S105
_PROJECT_A = "/var/verdis/a"
_PROJECT_B = "/var/verdis/b"
_PROJECT_X = "/var/verdis/x"
_PROJECT_P1 = "/var/verdis/persist"
_PROJECT_P2 = "/var/verdis/persist2"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_scheduler(tmp_path: Path) -> VerdisScheduler:
    """Create a VerdisScheduler backed by a temp SQLite file."""
    db = tmp_path / "test.db"
    guard = IdleGuard(
        backend=FakeIdleBackend(idle_seconds=999.0),
        config=IdleGuardConfig(),
    )
    return VerdisScheduler(db_path=db, idle_guard=guard)


# ---------------------------------------------------------------------------
# Tests — cron jobs
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_add_cron_job_returns_id(tmp_path: Path) -> None:
    """add_cron_job should return a string job ID starting with 'cron-'."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        job_id = sched.add_cron_job("0 2 * * *", _PROJECT)
        assert job_id.startswith("cron-")
        assert len(job_id) > len("cron-")
    finally:
        await sched.shutdown(wait=False)


@pytest.mark.asyncio()
async def test_cron_trigger_next_fire_time(tmp_path: Path) -> None:
    """CronTrigger configured via add_cron_job should produce a valid
    next fire time."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        job_id = sched.add_cron_job("30 3 * * *", _PROJECT)
        jobs = sched.list_jobs()
        matching = [j for j in jobs if j["id"] == job_id]
        assert len(matching) == 1
        assert matching[0]["next_run_time"] is not None
    finally:
        await sched.shutdown(wait=False)


@pytest.mark.asyncio()
async def test_invalid_cron_expression(tmp_path: Path) -> None:
    """add_cron_job should raise ValueError for a bad cron expression."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        with pytest.raises(ValueError, match="Expected 5-field"):
            sched.add_cron_job("0 2 *", _PROJECT)
    finally:
        await sched.shutdown(wait=False)


# ---------------------------------------------------------------------------
# Tests — idle jobs
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_add_idle_job_returns_id(tmp_path: Path) -> None:
    """add_idle_job should return a string job ID starting with 'idle-'."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        job_id = sched.add_idle_job(_PROJECT)
        assert job_id.startswith("idle-")
    finally:
        await sched.shutdown(wait=False)


@pytest.mark.asyncio()
async def test_idle_job_has_interval_trigger(tmp_path: Path) -> None:
    """Idle job trigger string should mention 'interval'."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        job_id = sched.add_idle_job(_PROJECT)
        jobs = sched.list_jobs()
        matching = [j for j in jobs if j["id"] == job_id]
        assert len(matching) == 1
        assert "interval" in matching[0]["trigger"]
    finally:
        await sched.shutdown(wait=False)


# ---------------------------------------------------------------------------
# Tests — list_jobs
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_list_jobs_returns_all(tmp_path: Path) -> None:
    """list_jobs should return all scheduled jobs."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        sched.add_cron_job("0 2 * * *", _PROJECT_A)
        sched.add_idle_job(_PROJECT_B)
        jobs = sched.list_jobs()
        assert len(jobs) == 2
        ids = {j["id"] for j in jobs}
        assert any(i.startswith("cron-") for i in ids)
        assert any(i.startswith("idle-") for i in ids)
    finally:
        await sched.shutdown(wait=False)


@pytest.mark.asyncio()
async def test_list_jobs_contains_expected_keys(tmp_path: Path) -> None:
    """Each job dict should contain the expected metadata keys."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        sched.add_cron_job("0 2 * * *", _PROJECT_X)
        jobs = sched.list_jobs()
        assert len(jobs) == 1
        expected_keys = {
            "id",
            "name",
            "trigger",
            "next_run_time",
            "max_instances",
            "coalesce",
            "misfire_grace_time",
        }
        assert expected_keys.issubset(jobs[0].keys())
    finally:
        await sched.shutdown(wait=False)


# ---------------------------------------------------------------------------
# Tests — remove_job
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_remove_job_success(tmp_path: Path) -> None:
    """remove_job should return True and actually remove the job."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        job_id = sched.add_cron_job("0 2 * * *", _PROJECT_X)
        assert sched.remove_job(job_id) is True
        assert len(sched.list_jobs()) == 0
    finally:
        await sched.shutdown(wait=False)


@pytest.mark.asyncio()
async def test_remove_job_not_found(tmp_path: Path) -> None:
    """remove_job should return False for a non-existent job ID."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        assert sched.remove_job("nonexistent-id") is False
    finally:
        await sched.shutdown(wait=False)


# ---------------------------------------------------------------------------
# Tests — job defaults (max_instances, coalesce, misfire_grace_time)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_max_instances_is_one(tmp_path: Path) -> None:
    """Jobs should have max_instances=1 to prevent concurrent execution."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        sched.add_cron_job("0 2 * * *", _PROJECT_X)
        jobs = sched.list_jobs()
        assert jobs[0]["max_instances"] == 1
    finally:
        await sched.shutdown(wait=False)


@pytest.mark.asyncio()
async def test_coalesce_is_true(tmp_path: Path) -> None:
    """Jobs should have coalesce=True to collapse missed runs."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        sched.add_cron_job("0 2 * * *", _PROJECT_X)
        jobs = sched.list_jobs()
        assert jobs[0]["coalesce"] is True
    finally:
        await sched.shutdown(wait=False)


@pytest.mark.asyncio()
async def test_misfire_grace_time(tmp_path: Path) -> None:
    """Jobs should have misfire_grace_time set to 1800 seconds."""
    sched = _make_scheduler(tmp_path)
    await sched.start()
    try:
        sched.add_cron_job("0 2 * * *", _PROJECT_X)
        jobs = sched.list_jobs()
        assert jobs[0]["misfire_grace_time"] == _MISFIRE_GRACE_TIME
    finally:
        await sched.shutdown(wait=False)


# ---------------------------------------------------------------------------
# Tests — persistence across scheduler restarts
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_job_store_persistence(tmp_path: Path) -> None:
    """Jobs should survive scheduler shutdown and reload from SQLite."""
    db = tmp_path / "persist.db"
    guard = IdleGuard(
        backend=FakeIdleBackend(idle_seconds=999.0),
        config=IdleGuardConfig(),
    )

    # Create scheduler, add jobs, shut down
    sched1 = VerdisScheduler(db_path=db, idle_guard=guard)
    await sched1.start()
    cron_id = sched1.add_cron_job("0 4 * * *", _PROJECT_P1)
    idle_id = sched1.add_idle_job(_PROJECT_P2)
    await sched1.shutdown(wait=False)

    # New scheduler instance pointing at the same DB
    sched2 = VerdisScheduler(db_path=db, idle_guard=guard)
    await sched2.start()
    try:
        jobs = sched2.list_jobs()
        job_ids = {j["id"] for j in jobs}
        assert cron_id in job_ids, f"Cron job {cron_id} not persisted"
        assert idle_id in job_ids, f"Idle job {idle_id} not persisted"
    finally:
        await sched2.shutdown(wait=False)
