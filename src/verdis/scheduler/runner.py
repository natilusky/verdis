# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false, reportUnnecessaryComparison=false
"""Background daemon runner for Verdis scheduled analysis.

Wraps :class:`VerdisScheduler` and owns the full lifecycle: signal
handling, caffeinate integration (macOS idle-sleep prevention),
directory/file security, and graceful shutdown.
"""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
from pathlib import Path

import structlog

from verdis.db.engine import DEFAULT_DB_PATH
from verdis.observability.logging import configure_structlog
from verdis.scheduler.scheduler import VerdisScheduler

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_VERDIS_DIR = Path.home() / ".verdis"
_DIR_MODE = 0o700
_FILE_MODE = 0o600


# ---------------------------------------------------------------------------
# DaemonRunner
# ---------------------------------------------------------------------------


class DaemonRunner:
    """Long-lived daemon that owns a :class:`VerdisScheduler` lifecycle.

    Args:
        db_path: Path to the SQLite database.  Defaults to
            ``~/.verdis/verdis.db``.
        verdis_dir: Path to the Verdis config directory.  Defaults to
            ``~/.verdis/``.
        enable_caffeinate: Whether to spawn ``caffeinate -i -w <pid>``
            to prevent idle sleep during active analysis.
    """

    def __init__(
        self,
        db_path: Path | None = None,
        verdis_dir: Path | None = None,
        *,
        enable_caffeinate: bool = True,
        enable_tracing: bool = True,
    ) -> None:
        self._db_path = db_path or DEFAULT_DB_PATH
        self._verdis_dir = verdis_dir or _VERDIS_DIR
        self._enable_caffeinate = enable_caffeinate
        self._enable_tracing = enable_tracing
        self._scheduler: VerdisScheduler | None = None
        self._caffeinate_proc: subprocess.Popen[bytes] | None = None
        self._shutdown_event: asyncio.Event | None = None

    # -- directory / security helpers ----------------------------------------

    @staticmethod
    def _ensure_directory(path: Path, mode: int = _DIR_MODE) -> None:
        """Create *path* if it does not exist and set permissions.

        Args:
            path: Directory to create.
            mode: POSIX permission bits.  Defaults to ``0o700``.
        """
        path.mkdir(parents=True, exist_ok=True)
        path.chmod(mode)
        logger.debug("directory_ensured", path=str(path), mode=oct(mode))

    @staticmethod
    def _secure_db_files(db_path: Path, mode: int = _FILE_MODE) -> None:
        """Set restrictive permissions on database and WAL/SHM files.

        Args:
            db_path: Path to the main ``verdis.db`` file.
            mode: POSIX permission bits.  Defaults to ``0o600``.
        """
        for suffix in ("", "-wal", "-shm"):
            candidate = db_path.parent / (db_path.name + suffix)
            if candidate.exists():
                candidate.chmod(mode)
                logger.debug(
                    "db_file_secured",
                    path=str(candidate),
                    mode=oct(mode),
                )

    # -- caffeinate ----------------------------------------------------------

    def _start_caffeinate(self) -> None:
        """Spawn ``caffeinate -i -w <pid>`` to prevent idle sleep.

        The ``-w`` flag causes caffeinate to exit automatically when the
        parent process (this daemon) terminates.
        """
        if not self._enable_caffeinate:
            return
        try:
            self._caffeinate_proc = subprocess.Popen(  # noqa: S603
                ["caffeinate", "-i", "-w", str(os.getpid())],  # noqa: S607
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            logger.info(
                "caffeinate_started",
                pid=self._caffeinate_proc.pid,
                watched_pid=os.getpid(),
            )
        except FileNotFoundError:
            logger.warning("caffeinate_not_found")

    def _stop_caffeinate(self) -> None:
        """Terminate the caffeinate process if it is still running."""
        if self._caffeinate_proc is not None:
            try:
                self._caffeinate_proc.terminate()
                self._caffeinate_proc.wait(timeout=5)
                logger.info("caffeinate_stopped")
            except Exception:
                logger.debug("caffeinate_cleanup_error", exc_info=True)
            finally:
                self._caffeinate_proc = None

    # -- signal handling -----------------------------------------------------

    def _handle_shutdown(self) -> None:
        """Set the shutdown event (called from signal handler)."""
        if self._shutdown_event is not None:
            self._shutdown_event.set()
        logger.info("shutdown_signal_received")

    # -- main run loop -------------------------------------------------------

    async def run(self) -> None:
        """Run the daemon until a shutdown signal is received.

        Sets up signal handlers, starts caffeinate, ensures directory
        security, starts the scheduler, and awaits the shutdown event.
        On shutdown the scheduler is stopped gracefully and caffeinate
        is cleaned up.
        """
        configure_structlog(daemon_mode=True)

        # Optional OTel tracing to local Jaeger via OTLP gRPC.
        tracing_cleanup = None
        if self._enable_tracing:
            from verdis.observability.tracing import instrument_httpx, setup_tracing

            tracing_cleanup = setup_tracing()
            instrument_httpx()
            logger.info("tracing_enabled", endpoint="localhost:4317")

        loop = asyncio.get_running_loop()
        self._shutdown_event = asyncio.Event()

        # Platform-safe signal handling
        if sys.platform != "win32":
            loop.add_signal_handler(signal.SIGTERM, self._handle_shutdown)
            loop.add_signal_handler(signal.SIGINT, self._handle_shutdown)

        # Ensure ~/.verdis/ exists with correct permissions
        self._ensure_directory(self._verdis_dir)

        # Secure database files
        self._secure_db_files(self._db_path)

        # Start caffeinate
        self._start_caffeinate()

        # Create and start the scheduler
        self._scheduler = VerdisScheduler(db_path=self._db_path)

        try:
            await self._scheduler.start()
            logger.info(
                "daemon_running",
                db_path=str(self._db_path),
                verdis_dir=str(self._verdis_dir),
                pid=os.getpid(),
            )
            await self._shutdown_event.wait()
        finally:
            logger.info("daemon_shutting_down")
            if self._scheduler is not None:
                await self._scheduler.shutdown(wait=True)
            self._stop_caffeinate()
            if tracing_cleanup is not None:
                tracing_cleanup()
            logger.info("daemon_stopped")
