# pyright: reportUnknownParameterType=false, reportMissingTypeArgument=false, reportUnknownVariableType=false
"""Project repository for managing project records."""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog
from sqlalchemy import func, select

from verdis.db.engine import get_session
from verdis.db.models import FileRecord, FindingRecord, Project

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = structlog.get_logger(__name__)


class ProjectRepository:
    """CRUD operations for the projects table."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save_project(
        self,
        name: str,
        path: str,
        *,
        language: str = "unknown",
        file_count: int = 0,
        total_lines: int = 0,
    ) -> str:
        """Create or update a project. Returns the project ID.

        If a project with the same path already exists, updates it.
        """
        async with get_session(self._session_factory) as session:
            stmt = select(Project).where(Project.path == path)
            result = await session.execute(stmt)
            project = result.scalar_one_or_none()

            if project is not None:
                project.name = name
                project.language = language
                project.file_count = file_count
                project.total_lines = total_lines
                logger.info("project_updated", project_id=project.id, path=path)
            else:
                project = Project(
                    name=name,
                    path=path,
                    language=language,
                    file_count=file_count,
                    total_lines=total_lines,
                )
                session.add(project)
                await session.flush()  # Assign default ID before reading it
                logger.info("project_created", project_id=project.id, path=path)

            return project.id

    async def get_project(self, project_id: str) -> dict | None:
        """Fetch a project by ID."""
        async with get_session(self._session_factory) as session:
            stmt = select(Project).where(Project.id == project_id)
            result = await session.execute(stmt)
            project = result.scalar_one_or_none()
            if project is None:
                return None
            return {
                "id": project.id,
                "name": project.name,
                "path": project.path,
                "language": project.language,
                "file_count": project.file_count,
                "total_lines": project.total_lines,
                "created_at": project.created_at.isoformat(),
                "updated_at": project.updated_at.isoformat(),
            }

    async def get_project_by_path(self, path: str) -> dict | None:
        """Fetch a project by its file system path."""
        async with get_session(self._session_factory) as session:
            stmt = select(Project).where(Project.path == path)
            result = await session.execute(stmt)
            project = result.scalar_one_or_none()
            if project is None:
                return None
            return {
                "id": project.id,
                "name": project.name,
                "path": project.path,
                "language": project.language,
                "file_count": project.file_count,
                "total_lines": project.total_lines,
                "created_at": project.created_at.isoformat(),
                "updated_at": project.updated_at.isoformat(),
            }

    async def list_projects(self) -> list[dict]:
        """List all projects with finding counts."""
        async with get_session(self._session_factory) as session:
            # Subquery for finding count per project
            findings_count = (
                select(
                    FileRecord.project_id,
                    func.count(FindingRecord.id).label("findings_count"),
                )
                .join(FindingRecord, FileRecord.id == FindingRecord.file_id, isouter=True)
                .group_by(FileRecord.project_id)
                .subquery()
            )

            stmt = (
                select(Project, findings_count.c.findings_count)
                .outerjoin(findings_count, Project.id == findings_count.c.project_id)
                .order_by(Project.updated_at.desc())
            )

            result = await session.execute(stmt)
            rows = result.all()

            return [
                {
                    "id": project.id,
                    "name": project.name,
                    "path": project.path,
                    "language": project.language,
                    "file_count": project.file_count,
                    "findings_count": count or 0,
                    "updated_at": project.updated_at.isoformat(),
                }
                for project, count in rows
            ]

    async def delete_project(self, project_id: str) -> bool:
        """Delete a project and cascade to all related records.

        Returns True if the project was found and deleted.
        """
        async with get_session(self._session_factory) as session:
            stmt = select(Project).where(Project.id == project_id)
            result = await session.execute(stmt)
            project = result.scalar_one_or_none()
            if project is None:
                return False

            await session.delete(project)
            logger.info("project_deleted", project_id=project_id)
            return True
