# pyright: reportUnknownParameterType=false, reportMissingTypeArgument=false, reportUnknownVariableType=false, reportUnknownMemberType=false
"""Session repository for managing analysis session records."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import select

from verdis.db.engine import get_session
from verdis.db.models import AnalysisSession, SessionStatus

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = structlog.get_logger(__name__)


class SessionRepository:
    """CRUD operations for the analysis_sessions table."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create_session(self, project_id: str) -> str:
        """Start a new analysis session. Returns the session ID."""
        async with get_session(self._session_factory) as session:
            analysis_session = AnalysisSession(project_id=project_id)
            session.add(analysis_session)
            await session.flush()  # Assign default ID before reading it
            logger.info(
                "analysis_session_created",
                session_id=analysis_session.id,
                project_id=project_id,
            )
            return analysis_session.id

    async def complete_session(
        self,
        session_id: str,
        findings_count: int,
        duration_seconds: float,
    ) -> None:
        """Mark a session as completed."""
        async with get_session(self._session_factory) as session:
            stmt = select(AnalysisSession).where(AnalysisSession.id == session_id)
            result = await session.execute(stmt)
            analysis_session = result.scalar_one_or_none()
            if analysis_session is None:
                logger.warning("session_not_found", session_id=session_id)
                return

            analysis_session.status = SessionStatus.COMPLETED
            analysis_session.completed_at = datetime.now(tz=UTC)
            analysis_session.findings_count = findings_count
            analysis_session.duration_seconds = duration_seconds

            logger.info(
                "analysis_session_completed",
                session_id=session_id,
                findings_count=findings_count,
                duration_seconds=round(duration_seconds, 2),
            )

    async def fail_session(self, session_id: str, error_message: str) -> None:
        """Mark a session as failed."""
        async with get_session(self._session_factory) as session:
            stmt = select(AnalysisSession).where(AnalysisSession.id == session_id)
            result = await session.execute(stmt)
            analysis_session = result.scalar_one_or_none()
            if analysis_session is None:
                logger.warning("session_not_found", session_id=session_id)
                return

            analysis_session.status = SessionStatus.FAILED
            analysis_session.completed_at = datetime.now(tz=UTC)
            analysis_session.error_message = self._sanitize_error(error_message)

            logger.info(
                "analysis_session_failed",
                session_id=session_id,
                error=error_message[:200],
            )

    async def get_session(self, session_id: str) -> dict | None:
        """Fetch a session by ID."""
        async with get_session(self._session_factory) as session:
            stmt = select(AnalysisSession).where(AnalysisSession.id == session_id)
            result = await session.execute(stmt)
            analysis_session = result.scalar_one_or_none()
            if analysis_session is None:
                return None
            return self._to_dict(analysis_session)

    async def list_sessions(
        self,
        project_id: str,
        *,
        limit: int = 10,
    ) -> list[dict]:
        """List recent sessions for a project, newest first."""
        async with get_session(self._session_factory) as session:
            stmt = (
                select(AnalysisSession)
                .where(AnalysisSession.project_id == project_id)
                .order_by(AnalysisSession.started_at.desc())
                .limit(limit)
            )
            result = await session.execute(stmt)
            sessions = result.scalars().all()
            return [self._to_dict(s) for s in sessions]

    @staticmethod
    def _sanitize_error(msg: str, max_len: int = 500) -> str:
        """Strip potential secrets and truncate error messages.

        Redacts tokens, keys, passwords, and other sensitive credentials
        before storing error messages.

        Args:
            msg: The error message to sanitize.
            max_len: Maximum length after sanitization.

        Returns:
            Sanitized error message with secrets redacted.
        """
        sanitized = re.sub(
            r"(token|key|password|secret|auth|credential)[\s=:]+\S+",
            r"\1=***REDACTED***",
            msg,
            flags=re.IGNORECASE,
        )
        return sanitized[:max_len] if len(sanitized) > max_len else sanitized

    @staticmethod
    def _to_dict(s: AnalysisSession) -> dict:
        """Convert AnalysisSession model to dictionary.

        Args:
            s: The AnalysisSession model instance.

        Returns:
            Dictionary representation with ISO-formatted timestamps.
        """
        return {
            "id": s.id,
            "project_id": s.project_id,
            "status": s.status.value,
            "started_at": s.started_at.isoformat(),
            "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            "findings_count": s.findings_count,
            "error_message": s.error_message,
            "duration_seconds": s.duration_seconds,
        }
