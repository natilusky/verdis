# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportAttributeAccessIssue=false
"""Job scheduling for Verdis — wraps APScheduler v3 AsyncIOScheduler.

Provides cron-based and idle-triggered background analysis scheduling
with SQLAlchemy-backed job persistence in the Verdis database.

Note: APScheduler v3 uses pickle for job serialisation internally.
This is safe here as the job store is a local SQLite file that only
Verdis itself reads/writes — no untrusted data is deserialised.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

import structlog
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_MISSED, JobEvent
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.exc import OperationalError

from verdis.db.engine import DEFAULT_DB_PATH
from verdis.scheduler.idle import FakeIdleBackend, IdleGuard, IdleGuardConfig, MacOSIdleBackend

if TYPE_CHECKING:
    from pathlib import Path

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Default scheduling constants
# ---------------------------------------------------------------------------

_IDLE_POLL_SECONDS = 30
_MISFIRE_GRACE_TIME = 1800  # 30 minutes


# ---------------------------------------------------------------------------
# Stub job functions (module-level for APScheduler serialisation)
# ---------------------------------------------------------------------------


def _run_cron_analysis(project_path: str) -> None:
    """Placeholder for cron-triggered analysis.

    Will be wired to the real AnalysisEngine in a later sprint.
    """
    logger.info("cron_analysis_triggered", project_path=project_path)


def _run_idle_analysis(project_path: str) -> None:
    """Placeholder for idle-triggered analysis.

    The idle guard gate is checked inside :func:`_idle_job_wrapper`;
    this function is the actual work once the gate passes.
    """
    logger.info("idle_analysis_triggered", project_path=project_path)


# ---------------------------------------------------------------------------
# VerdisScheduler
# ---------------------------------------------------------------------------


class VerdisScheduler:
    """High-level scheduler wrapping APScheduler v3 AsyncIOScheduler.

    Args:
        db_path: Path to the SQLite database file.  Defaults to
            ``~/.verdis/verdis.db``.
        idle_guard: Optional :class:`IdleGuard` instance used as the gate
            for idle-triggered jobs.  A fake (always-idle) guard is created
            when ``None``.
    """

    def __init__(
        self,
        db_path: Path | None = None,
        idle_guard: IdleGuard | None = None,
    ) -> None:
        self._db_path = db_path or DEFAULT_DB_PATH
        self._idle_guard = idle_guard or IdleGuard(
            backend=FakeIdleBackend(idle_seconds=999.0),
            config=IdleGuardConfig(),
        )

        jobstores: dict[str, SQLAlchemyJobStore] = {
            "default": SQLAlchemyJobStore(
                url=f"sqlite:///{self._db_path}",
                tablename="apscheduler_jobs",
                engine_options={"pool_pre_ping": True},
            ),
        }

        job_defaults: dict[str, Any] = {
            "max_instances": 1,
            "coalesce": True,
            "misfire_grace_time": _MISFIRE_GRACE_TIME,
        }

        self._scheduler = AsyncIOScheduler(
            jobstores=jobstores,
            job_defaults=job_defaults,
        )
        self._scheduler.add_listener(self._on_job_event, EVENT_JOB_ERROR | EVENT_JOB_MISSED)

    # -- lifecycle -----------------------------------------------------------

    async def start(self) -> None:
        """Start the scheduler inside a running async event loop."""
        try:
            self._scheduler.start()
            logger.info("scheduler_started", db_path=str(self._db_path))
        except OperationalError:
            # APScheduler issue #499 — stale SQLite lock on reload.
            # OperationalError fires from jobstore.start() which runs
            # before state is set to RUNNING, so retrying is safe.
            logger.warning("scheduler_start_operational_error", recovering=True)
            try:
                self._scheduler.start()
            except Exception:
                logger.error("scheduler_start_retry_failed", exc_info=True)
                raise

    async def shutdown(self, wait: bool = True) -> None:
        """Shut down the scheduler gracefully.

        Args:
            wait: If ``True``, wait for running jobs to finish.
        """
        self._scheduler.shutdown(wait=wait)
        logger.info("scheduler_shutdown", wait=wait)

    # -- job management ------------------------------------------------------

    def add_cron_job(self, cron_expr: str, project_path: str) -> str:
        """Schedule a cron-triggered analysis job.

        Args:
            cron_expr: A cron expression, e.g. ``"0 2 * * *"``.
            project_path: Filesystem path to analyse.

        Returns:
            The job ID string.
        """
        parts = cron_expr.strip().split()
        if len(parts) != 5:
            msg = f"Expected 5-field cron expression, got {len(parts)}: {cron_expr!r}"
            raise ValueError(msg)

        minute, hour, day, month, day_of_week = parts
        trigger = CronTrigger(
            minute=minute,
            hour=hour,
            day=day,
            month=month,
            day_of_week=day_of_week,
        )
        job_id = f"cron-{uuid.uuid4().hex[:12]}"
        self._scheduler.add_job(
            _run_cron_analysis,
            trigger=trigger,
            id=job_id,
            kwargs={"project_path": project_path},
            replace_existing=True,
        )
        logger.info(
            "cron_job_added",
            job_id=job_id,
            cron_expr=cron_expr,
            project_path=project_path,
        )
        return job_id

    def add_idle_job(self, project_path: str) -> str:
        """Schedule an idle-triggered analysis job.

        The job fires every 30 seconds but the actual work only runs when
        :meth:`IdleGuard.is_idle` returns ``True``.

        Args:
            project_path: Filesystem path to analyse.

        Returns:
            The job ID string.
        """
        trigger = IntervalTrigger(seconds=_IDLE_POLL_SECONDS)
        job_id = f"idle-{uuid.uuid4().hex[:12]}"
        self._scheduler.add_job(
            _idle_job_wrapper,
            trigger=trigger,
            id=job_id,
            kwargs={
                "project_path": project_path,
            },
            replace_existing=True,
        )
        logger.info("idle_job_added", job_id=job_id, project_path=project_path)
        return job_id

    def list_jobs(self) -> list[dict[str, Any]]:
        """Return a list of dicts describing all scheduled jobs."""
        results: list[dict[str, Any]] = []
        for job in self._scheduler.get_jobs():
            info: dict[str, Any] = {
                "id": job.id,
                "name": job.name,
                "trigger": str(job.trigger),
                "next_run_time": (job.next_run_time.isoformat() if job.next_run_time else None),
                "max_instances": job.max_instances,
                "coalesce": job.coalesce,
                "misfire_grace_time": job.misfire_grace_time,
            }
            results.append(info)
        return results

    def remove_job(self, job_id: str) -> bool:
        """Remove a job by its ID.

        Args:
            job_id: The job identifier returned by ``add_cron_job`` or
                ``add_idle_job``.

        Returns:
            ``True`` if the job was removed, ``False`` if not found.
        """
        try:
            self._scheduler.remove_job(job_id)
            logger.info("job_removed", job_id=job_id)
            return True
        except Exception:
            logger.debug("job_remove_not_found", job_id=job_id)
            return False

    # -- internal ------------------------------------------------------------

    @staticmethod
    def _on_job_event(event: JobEvent) -> None:
        """Log scheduler job events (errors and misfires)."""
        if event.code == EVENT_JOB_ERROR:
            logger.error(
                "scheduler_job_error",
                job_id=event.job_id,
                exception=str(event.exception),
            )
        elif event.code == EVENT_JOB_MISSED:
            logger.warning("scheduler_job_missed", job_id=event.job_id)


# ---------------------------------------------------------------------------
# Module-level idle wrapper (must be serialisable by APScheduler)
# ---------------------------------------------------------------------------


async def _idle_job_wrapper(
    project_path: str,
) -> None:
    """Gate for idle jobs — only runs analysis when idle.

    This is a module-level async function so APScheduler can reference it
    by qualified name.  A fresh ``IdleGuard`` is constructed on each
    invocation to avoid pickling mutable state into the SQLite job store.
    """
    idle_guard = IdleGuard(backend=MacOSIdleBackend(), config=IdleGuardConfig())
    if not await idle_guard.is_idle():
        logger.debug("idle_job_skipped_not_idle", project_path=project_path)
        return
    _run_idle_analysis(project_path=project_path)
