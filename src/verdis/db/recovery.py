"""SQLite WAL recovery and integrity checking for Verdis."""

from __future__ import annotations

import asyncio
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import aiosqlite
import structlog

logger = structlog.get_logger(__name__)

__all__ = ["DatabaseRecovery", "IntegrityResult", "RecoveryResult"]


@dataclass
class IntegrityResult:
    """Result of database integrity check.

    Attributes:
        is_ok: True if database passes integrity check.
        errors: List of error messages if integrity check failed.
        recovery_action: Recommended action: "none", "vacuum", or "rebuild".
    """

    is_ok: bool
    errors: list[str]
    recovery_action: str


@dataclass
class RecoveryResult:
    """Result of database recovery attempt.

    Attributes:
        success: True if recovery completed successfully.
        action_taken: Action performed: "vacuum", "rebuild", or "none".
        backup_path: Path to backup file if one was created, else None.
        errors: List of error messages if recovery failed.
    """

    success: bool
    action_taken: str
    backup_path: Path | None
    errors: list[str]


class DatabaseRecovery:
    """SQLite WAL recovery and integrity checking.

    On startup: runs PRAGMA integrity_check.
    If corruption detected: backs up current DB, attempts recovery,
    rebuilds from scratch if needed.
    """

    INTEGRITY_CHECK_TIMEOUT = 30.0  # seconds
    MAX_BACKUPS = 10

    def __init__(self, db_path: Path) -> None:
        """Initialize recovery handler.

        Args:
            db_path: Path to the SQLite database file.
        """
        self.db_path = db_path
        self._backup_dir = db_path.parent / ".verdis-backups"

    async def check_integrity(self) -> IntegrityResult:
        """Run PRAGMA integrity_check on the database.

        Returns:
            IntegrityResult with is_ok, errors list, and recovery_action.
        """
        if not self.db_path.exists():
            logger.info("db_does_not_exist", path=str(self.db_path))
            return IntegrityResult(is_ok=True, errors=[], recovery_action="none")

        try:
            async with asyncio.timeout(self.INTEGRITY_CHECK_TIMEOUT):
                async with aiosqlite.connect(str(self.db_path)) as db:
                    cursor = await db.execute("PRAGMA integrity_check")
                    result = await cursor.fetchall()

                    if result and len(result) == 1 and result[0][0] == "ok":
                        logger.info(
                            "db_integrity_check_passed",
                            path=str(self.db_path),
                        )
                        return IntegrityResult(
                            is_ok=True,
                            errors=[],
                            recovery_action="none",
                        )

                    # Integrity check failed
                    errors = [str(row[0]) for row in result]
                    logger.warning(
                        "db_integrity_check_failed",
                        path=str(self.db_path),
                        error_count=len(errors),
                    )
                    return IntegrityResult(
                        is_ok=False,
                        errors=errors,
                        recovery_action="rebuild",
                    )

        except TimeoutError:
            logger.warning(
                "db_integrity_check_timeout",
                path=str(self.db_path),
                timeout_seconds=self.INTEGRITY_CHECK_TIMEOUT,
            )
            return IntegrityResult(
                is_ok=False,
                errors=["Integrity check timed out"],
                recovery_action="rebuild",
            )

        except (PermissionError, OSError) as e:
            error_msg = f"Integrity check I/O error: {e!s}"
            logger.exception(
                "db_integrity_check_io_error", path=str(self.db_path)
            )
            return IntegrityResult(
                is_ok=False,
                errors=[error_msg],
                recovery_action="none",
            )

        except Exception as e:
            error_msg = f"Integrity check failed: {e!s}"
            logger.exception("db_integrity_check_error", path=str(self.db_path))
            return IntegrityResult(
                is_ok=False,
                errors=[error_msg],
                recovery_action="rebuild",
            )

    async def quick_check(self) -> bool:
        """Run PRAGMA quick_check (faster, less thorough).

        Returns:
            True if quick check passes, False otherwise.
        """
        if not self.db_path.exists():
            return True

        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                cursor = await db.execute("PRAGMA quick_check")
                result = await cursor.fetchall()

                if result and len(result) == 1 and result[0][0] == "ok":
                    logger.info(
                        "db_quick_check_passed",
                        path=str(self.db_path),
                    )
                    return True

                logger.warning(
                    "db_quick_check_failed",
                    path=str(self.db_path),
                )
                return False

        except Exception as e:
            logger.exception(
                "db_quick_check_error",
                path=str(self.db_path),
                error=str(e),
            )
            return False

    async def backup_database(self) -> Path:
        """Create a timestamped backup of the current database.

        Automatically cleans up old backups beyond MAX_BACKUPS.

        Returns:
            Path to the backup file.
        """
        self._backup_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = self._backup_dir / f"verdis-backup-{timestamp}.db"

        try:
            shutil.copy2(self.db_path, backup_path)
            logger.info(
                "db_backup_created",
                original=str(self.db_path),
                backup=str(backup_path),
            )
            self._cleanup_old_backups()
            return backup_path
        except Exception as e:
            logger.exception(
                "db_backup_failed",
                original=str(self.db_path),
                error=str(e),
            )
            raise

    def _cleanup_old_backups(self) -> None:
        """Remove old backups, keeping only the most recent MAX_BACKUPS."""
        if not self._backup_dir.exists():
            return

        backups = sorted(
            self._backup_dir.glob("verdis-backup-*.db"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old_backup in backups[self.MAX_BACKUPS:]:
            try:
                old_backup.unlink()
                logger.debug(
                    "db_old_backup_removed", path=str(old_backup)
                )
            except OSError as e:
                logger.warning(
                    "db_old_backup_removal_failed",
                    path=str(old_backup),
                    error=str(e),
                )

    async def recover(self) -> RecoveryResult:
        """Attempt database recovery.

        Steps:
        1. Backup current DB
        2. Try PRAGMA quick_check
        3. If quick check passes: vacuum and reindex
        4. If fails: backup and rebuild from scratch

        Returns:
            RecoveryResult with success, action_taken, backup_path, and errors.
        """
        if not self.db_path.exists():
            logger.info(
                "db_does_not_exist_no_recovery_needed",
                path=str(self.db_path),
            )
            return RecoveryResult(
                success=True,
                action_taken="none",
                backup_path=None,
                errors=[],
            )

        try:
            # Step 1: Backup current database
            backup_path = await self.backup_database()

            # Step 2: Quick integrity check
            if await self.quick_check():
                # Step 3: Vacuum and reindex
                logger.info(
                    "db_recovery_vacuuming",
                    path=str(self.db_path),
                )
                try:
                    async with aiosqlite.connect(str(self.db_path)) as db:
                        await db.execute("VACUUM")
                        await db.execute("REINDEX")
                        await db.commit()
                    logger.info(
                        "db_recovery_vacuum_success",
                        path=str(self.db_path),
                    )
                    return RecoveryResult(
                        success=True,
                        action_taken="vacuum",
                        backup_path=backup_path,
                        errors=[],
                    )
                except Exception as e:
                    logger.warning(
                        "db_recovery_vacuum_failed",
                        error=str(e),
                    )
                    # Fall through to rebuild
            else:
                logger.warning(
                    "db_quick_check_failed_will_rebuild",
                    path=str(self.db_path),
                )

            # Step 4: Rebuild from scratch
            logger.info(
                "db_recovery_rebuilding",
                path=str(self.db_path),
            )
            await self.rebuild_database()

            return RecoveryResult(
                success=True,
                action_taken="rebuild",
                backup_path=backup_path,
                errors=[],
            )

        except Exception as e:
            error_msg = f"Recovery failed: {e!s}"
            logger.exception(
                "db_recovery_failed",
                path=str(self.db_path),
            )
            return RecoveryResult(
                success=False,
                action_taken="none",
                backup_path=None,
                errors=[error_msg],
            )

    async def rebuild_database(self) -> None:
        """Drop and recreate all tables from scratch.

        Imports and uses init_db from verdis.db.engine to reconstruct
        the database schema.

        Raises:
            Exception: If database recreation fails.
        """
        try:
            # Remove WAL/SHM files FIRST to avoid orphans if DB
            # deletion fails mid-way
            wal_path = Path(str(self.db_path) + "-wal")
            shm_path = Path(str(self.db_path) + "-shm")
            for path in [wal_path, shm_path]:
                try:
                    path.unlink(missing_ok=True)
                    logger.info(
                        "db_wal_file_removed",
                        path=str(path),
                    )
                except OSError as e:
                    logger.warning(
                        "db_wal_file_removal_failed",
                        path=str(path),
                        error=str(e),
                    )

            # Remove corrupted database file
            if self.db_path.exists():
                self.db_path.unlink()
                logger.info(
                    "db_old_database_removed",
                    path=str(self.db_path),
                )

            # Recreate database with fresh schema
            from verdis.db.engine import get_engine, init_db

            engine = get_engine(self.db_path)
            await init_db(engine)
            await engine.dispose()

            logger.info(
                "db_rebuilt_successfully",
                path=str(self.db_path),
            )

        except Exception as e:
            logger.exception(
                "db_rebuild_failed",
                path=str(self.db_path),
                error=str(e),
            )
            raise
