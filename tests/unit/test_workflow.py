"""Unit tests for the LangGraph analysis workflow."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from nexus.agents.workflow import AnalysisWorkflow, WorkflowState
from nexus.models.finding import Finding


def _make_finding(agent: str = "cto") -> Finding:
    return Finding(
        file_path="app.py",
        line_start=10,
        line_end=15,
        severity="MEDIUM",
        confidence="Likely",
        title=f"Issue from {agent}",
        description="Test finding.",
        agent_name=agent,
        rule_id="GEN001",
    )


@pytest.mark.asyncio
async def test_workflow_runs_full_pipeline() -> None:
    """Workflow executes agents and persists findings."""
    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(return_value=[_make_finding()])

    mock_findings_store = MagicMock()
    mock_findings_store.save_findings = AsyncMock(return_value=1)

    workflow = AnalysisWorkflow(
        crew=mock_crew,
        findings_store=mock_findings_store,
    )

    state = WorkflowState(
        project_path="/tmp/test",
        session_id="sess-001",
        project_id="proj-001",
        files=[("app.py", "x = 1", "python")],
    )

    result = await workflow.run(state)

    assert len(result.findings) == 1
    assert result.error is None
    mock_crew.analyze.assert_called_once()


@pytest.mark.asyncio
async def test_workflow_handles_crew_error() -> None:
    """Workflow skips failed files and continues."""
    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(side_effect=RuntimeError("LLM down"))

    workflow = AnalysisWorkflow(crew=mock_crew)

    state = WorkflowState(
        project_path="/tmp/test",
        session_id="sess-001",
        project_id="proj-001",
        files=[("app.py", "x = 1", "python")],
    )

    result = await workflow.run(state)
    # File error is logged and skipped, not fatal
    assert result.findings == []
    assert result.error is None


@pytest.mark.asyncio
async def test_workflow_no_persist_without_store() -> None:
    """Workflow works without a findings store."""
    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(return_value=[_make_finding()])

    workflow = AnalysisWorkflow(crew=mock_crew, findings_store=None)

    state = WorkflowState(
        project_path="/tmp/test",
        session_id="sess-001",
        project_id="proj-001",
        files=[("app.py", "x = 1", "python")],
    )

    result = await workflow.run(state)
    assert len(result.findings) == 1
    assert result.error is None


@pytest.mark.asyncio
async def test_workflow_multiple_files() -> None:
    """Workflow analyzes multiple files."""
    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(return_value=[_make_finding()])

    workflow = AnalysisWorkflow(crew=mock_crew)

    state = WorkflowState(
        project_path="/tmp/test",
        session_id="sess-001",
        project_id="proj-001",
        files=[
            ("app.py", "x = 1", "python"),
            ("util.py", "y = 2", "python"),
        ],
    )

    result = await workflow.run(state)
    # crew.analyze called once per file
    assert mock_crew.analyze.call_count == 2
    assert len(result.findings) == 2
