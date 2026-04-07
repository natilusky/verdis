"""Finding API endpoints — CRUD, triage, bulk actions, and analysis trigger."""
# pyright: reportUnknownParameterType=false, reportUnknownVariableType=false
# pyright: reportUnknownMemberType=false, reportMissingTypeArgument=false

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from verdis.api.deps import get_findings_store, get_project_repo, get_session_repo
from verdis.db.models import FindingState, Severity
from verdis.db.repos.base import FindingsFilter
from verdis.db.repos.project_repo import ProjectRepository  # noqa: TCH001
from verdis.db.repos.session_repo import SessionRepository  # noqa: TCH001
from verdis.db.repos.sqlite_store import SQLiteFindingsStore  # noqa: TCH001

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api", tags=["findings"])


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------


class TriageRequest(BaseModel):
    """Request body for changing a finding's triage state."""

    state: str = Field(..., description="Target state (e.g. ACKNOWLEDGED, DISMISSED)")
    reason: str = Field("", description="Optional reason for the state change")


class BulkTriageRequest(BaseModel):
    """Request body for bulk triage operations."""

    finding_ids: list[str] = Field(..., min_length=1, max_length=100)
    state: str
    reason: str = ""


class BulkTriageResponse(BaseModel):
    """Response for bulk triage operations."""

    updated: int
    errors: list[dict[str, str]]


class AnalyzeRequest(BaseModel):
    """Request body for triggering an analysis run."""

    project_path: str = Field(..., min_length=1)
    agents: list[str] = Field(default_factory=lambda: ["cto", "secops", "qa"])


class AnalyzeResponse(BaseModel):
    """Response for triggering an analysis run."""

    run_id: str


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/findings")
async def list_findings(
    project_id: str = Query(..., description="Project ID"),
    severity: str | None = Query(None, description="Filter by severity"),
    state: str | None = Query(None, description="Filter by state"),
    agent_name: str | None = Query(None, description="Filter by agent"),
    search: str | None = Query(None, description="Text search in file path"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    store: SQLiteFindingsStore = Depends(get_findings_store),  # noqa: B008
) -> list[dict]:
    """List findings with pagination and filtering."""
    filters = FindingsFilter(limit=limit, offset=offset)

    if severity is not None:
        try:
            filters.severity = Severity(severity)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid severity: {severity}") from None

    if state is not None:
        try:
            filters.state = FindingState(state)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid state: {state}") from None

    if agent_name is not None:
        filters.agent_name = agent_name
    if search is not None:
        filters.file_path = search

    summaries = await store.get_project_findings(project_id, filters)
    return [s.model_dump(mode="json") for s in summaries]


# Static paths MUST be registered before parameterized paths to avoid shadowing.
@router.get("/findings/stats/{project_id}")
async def get_findings_stats(
    project_id: str,
    store: SQLiteFindingsStore = Depends(get_findings_store),  # noqa: B008
) -> dict:
    """Get aggregated finding statistics for a project."""
    stats = await store.get_statistics(project_id)
    return stats.model_dump()


@router.post("/findings/bulk-triage")
async def bulk_triage(
    body: BulkTriageRequest,
    store: SQLiteFindingsStore = Depends(get_findings_store),  # noqa: B008
) -> BulkTriageResponse:
    """Apply a triage state change to multiple findings."""
    updated = 0
    errors: list[dict[str, str]] = []
    for fid in body.finding_ids:
        try:
            await store.update_finding_state(fid, body.state, body.reason)
            updated += 1
        except ValueError as e:
            errors.append({"finding_id": fid, "error": str(e)})
    return BulkTriageResponse(updated=updated, errors=errors)


@router.get("/findings/{finding_id}")
async def get_finding(
    finding_id: str,
    store: SQLiteFindingsStore = Depends(get_findings_store),  # noqa: B008
) -> dict:
    """Get full finding detail including evidence and state transitions."""
    result = await store.get_finding(finding_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    return result


@router.get("/findings/{finding_id}/history")
async def get_finding_history(
    finding_id: str,
    store: SQLiteFindingsStore = Depends(get_findings_store),  # noqa: B008
) -> list[dict]:
    """Get triage audit trail for a finding."""
    detail = await store.get_finding(finding_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    return detail.get("state_transitions", [])


@router.patch("/findings/{finding_id}/state")
async def update_finding_state(
    finding_id: str,
    body: TriageRequest,
    store: SQLiteFindingsStore = Depends(get_findings_store),  # noqa: B008
) -> dict:
    """Change a finding's triage state."""
    try:
        await store.update_finding_state(finding_id, body.state, body.reason)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return {"status": "updated", "finding_id": finding_id, "new_state": body.state}


@router.post("/analyze", response_model=AnalyzeResponse)
async def trigger_analysis(
    body: AnalyzeRequest,
    project_repo: ProjectRepository = Depends(get_project_repo),  # noqa: B008
    session_repo: SessionRepository = Depends(get_session_repo),  # noqa: B008
) -> AnalyzeResponse:
    """Trigger an analysis run and return the run_id.

    The actual analysis runs asynchronously. Use SSE or poll
    GET /api/runs/{run_id} to track progress.
    """
    import asyncio
    from pathlib import Path

    resolved = Path(body.project_path).resolve()
    if not resolved.exists():
        raise HTTPException(status_code=400, detail="Path does not exist")

    # Reject system directories to prevent filesystem enumeration
    _BLOCKED_PREFIXES = ("/etc", "/usr", "/bin", "/sbin", "/var", "/System", "/Library")
    if str(resolved) in ("/", ".") or any(str(resolved).startswith(p) for p in _BLOCKED_PREFIXES):
        raise HTTPException(status_code=400, detail="Path is not a valid project directory")

    project_name = resolved.name if resolved.is_dir() else resolved.parent.name

    # Run rglob in a thread to avoid blocking the event loop
    def _count_files() -> int:
        return sum(1 for f in resolved.rglob("*") if f.is_file()) if resolved.is_dir() else 1

    file_count = await asyncio.get_running_loop().run_in_executor(None, _count_files)

    project_id = await project_repo.save_project(
        name=project_name,
        path=str(resolved),
        file_count=file_count,
    )
    run_id = await session_repo.create_session(project_id)

    # TODO(sprint-8b): Wire up background analysis task here.
    # Currently a stub — marks the session as COMPLETED immediately so SSE
    # clients don't hang waiting for findings that will never arrive.
    await session_repo.complete_session(run_id, findings_count=0, duration_seconds=0.0)
    logger.info("analysis_triggered_stub", run_id=run_id, project_id=project_id, path=str(resolved))

    return AnalyzeResponse(run_id=run_id)
