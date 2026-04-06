"""FastAPI dependency injection for the Verdis dashboard API."""

from __future__ import annotations

from typing import TYPE_CHECKING

from verdis.db.repos.project_repo import ProjectRepository
from verdis.db.repos.session_repo import SessionRepository
from verdis.db.repos.sqlite_store import SQLiteFindingsStore

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Module-level state set by create_app()
_session_factory: async_sessionmaker[AsyncSession] | None = None


def set_session_factory(factory: async_sessionmaker[AsyncSession]) -> None:
    """Configure the shared session factory (called once at startup)."""
    global _session_factory  # noqa: PLW0603
    _session_factory = factory


def _get_factory() -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        msg = "Database session factory not initialized"
        raise RuntimeError(msg)
    return _session_factory


def get_findings_store() -> SQLiteFindingsStore:
    """FastAPI dependency: SQLiteFindingsStore."""
    return SQLiteFindingsStore(_get_factory())


def get_project_repo() -> ProjectRepository:
    """FastAPI dependency: ProjectRepository."""
    return ProjectRepository(_get_factory())


def get_session_repo() -> SessionRepository:
    """FastAPI dependency: SessionRepository."""
    return SessionRepository(_get_factory())
