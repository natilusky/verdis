# pyright: reportMissingParameterType=false, reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnusedFunction=false
"""Async SQLAlchemy engine and session management for Verdis.

Creates a SQLite engine with WAL mode for concurrent reads,
and provides an async session context manager for safe cleanup.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from sqlalchemy.ext.asyncio import AsyncEngine

logger = structlog.get_logger(__name__)

# Default database path inside user's home config
DEFAULT_DB_PATH = Path.home() / ".verdis" / "verdis.db"


def get_engine(
    db_path: Path | str | None = None,
    *,
    echo: bool = False,
    pool_size: int = 5,
    max_overflow: int = 10,
) -> AsyncEngine:
    """Create an async SQLAlchemy engine for SQLite.

    Args:
        db_path: Path to the SQLite database file. Defaults to ~/.verdis/verdis.db.
        echo: If True, log all SQL statements.
        pool_size: Connection pool size. Use 2 for dashboard server to avoid
            thread starvation with aiosqlite.
        max_overflow: Max connections beyond pool_size. Use 0 for dashboard.

    Returns:
        Configured AsyncEngine with WAL mode.
    """
    if db_path is None:
        try:
            from verdis.config import get_config

            cfg = get_config()
            db_path = cfg.logging.output_dir.parent / "verdis.db"
        except Exception:
            db_path = DEFAULT_DB_PATH

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    url = f"sqlite+aiosqlite:///{db_path}"

    engine = create_async_engine(
        url,
        echo=echo,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=False,  # Local SQLite — connections don't go stale in short CLI runs
        connect_args={"timeout": 30, "check_same_thread": False},
    )

    # Enable WAL mode and other pragmas on every new connection
    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        # Verify FK enforcement actually took effect
        cursor.execute("PRAGMA foreign_keys")
        fk_result = cursor.fetchone()
        if fk_result is None or fk_result[0] != 1:
            cursor.close()
            raise RuntimeError("Failed to enable SQLite foreign key constraints")
        cursor.execute("PRAGMA busy_timeout=1000")
        cursor.close()

    logger.info("db_engine_created", db_path=str(db_path))
    return engine


def get_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given engine.

    Args:
        engine: The AsyncEngine to bind sessions to.

    Returns:
        An async_sessionmaker that produces AsyncSession instances.
    """
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@asynccontextmanager
async def get_session(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Async context manager for database sessions with auto-cleanup.

    Commits on success, rolls back on exception.

    Args:
        factory: The session factory to create a session from.

    Yields:
        An AsyncSession instance.
    """
    session = factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def init_db(engine: AsyncEngine) -> None:
    """Create all tables from the ORM models.

    This is a convenience for testing and first-run setup. In production,
    use Alembic migrations instead.

    Args:
        engine: The AsyncEngine to create tables on.
    """
    from verdis.db.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    logger.info("db_tables_created")


async def verify_db(engine: AsyncEngine) -> bool:
    """Verify that the database is accessible and WAL mode is active.

    Args:
        engine: The AsyncEngine to verify.

    Returns:
        True if the database is healthy.
    """
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("PRAGMA journal_mode"))
            mode = result.scalar()
            if mode != "wal":
                logger.warning("db_not_wal_mode", journal_mode=mode)
                return False

            result = await conn.execute(text("PRAGMA foreign_keys"))
            fk_enabled = result.scalar()
            if not fk_enabled:
                logger.warning("db_foreign_keys_disabled")
                return False

        logger.info("db_verified", journal_mode="wal", foreign_keys=True)
        return True
    except Exception:
        logger.exception("db_verification_failed")
        return False
