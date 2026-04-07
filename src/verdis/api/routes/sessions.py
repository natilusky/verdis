"""Analysis session API endpoints."""
# pyright: reportUnknownParameterType=false, reportUnknownVariableType=false
# pyright: reportUnknownMemberType=false, reportMissingTypeArgument=false

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from verdis.api.deps import get_session_repo
from verdis.db.repos.session_repo import SessionRepository  # noqa: TCH001

router = APIRouter(prefix="/api", tags=["sessions"])


@router.get("/sessions")
async def list_sessions(
    project_id: str = Query(..., description="Project ID to list sessions for"),
    limit: int = Query(10, ge=1, le=100),
    repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
) -> list[dict]:
    """List analysis sessions for a project, newest first."""
    return await repo.list_sessions(project_id, limit=limit)


@router.get("/runs/{run_id}")
async def get_run(
    run_id: str,
    repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
) -> dict:
    """Get analysis run status by ID."""
    result = await repo.get_session(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return result
