"""Project API endpoints."""
# pyright: reportUnknownParameterType=false, reportUnknownVariableType=false
# pyright: reportUnknownMemberType=false, reportMissingTypeArgument=false

from __future__ import annotations

from fastapi import APIRouter, Depends

from verdis.api.deps import get_project_repo
from verdis.db.repos.project_repo import ProjectRepository  # noqa: TCH001

router = APIRouter(prefix="/api", tags=["projects"])


@router.get("/projects")
async def list_projects(
    repo: ProjectRepository = Depends(get_project_repo),  # noqa: B008
) -> list[dict]:
    """List all projects with finding counts."""
    return await repo.list_projects()
