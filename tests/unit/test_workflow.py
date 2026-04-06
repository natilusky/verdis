"""Unit tests for the LangGraph analysis workflow."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from verdis.agents.workflow import AnalysisWorkflow, WorkflowState
from verdis.models.finding import Finding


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
    # All files failed → error is set
    assert result.findings == []
    assert result.error is not None
    assert "1 file(s) failed" in result.error
    assert result.failed_files == ["app.py"]


@pytest.mark.asyncio
async def test_workflow_partial_failure_keeps_findings() -> None:
    """Workflow keeps findings from successful files when others fail."""
    call_count = {"n": 0}

    async def _analyze_side_effect(ctx):  # noqa: ANN001, ARG001
        call_count["n"] += 1
        if call_count["n"] == 1:
            return [_make_finding()]
        raise RuntimeError("LLM down")

    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(side_effect=_analyze_side_effect)

    workflow = AnalysisWorkflow(crew=mock_crew)

    state = WorkflowState(
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
        project_id="proj-001",
        files=[
            ("good.py", "x = 1", "python"),
            ("bad.py", "y = 2", "python"),
        ],
    )

    result = await workflow.run(state)
    assert len(result.findings) == 1
    assert result.error is None  # partial success, not all-fail
    assert result.failed_files == ["bad.py"]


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


@pytest.mark.asyncio
async def test_workflow_persist_error_sets_state_error() -> None:
    """Persistence failure sets state.error with 'Persistence failed' message."""
    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(return_value=[_make_finding()])

    mock_findings_store = MagicMock()
    mock_findings_store.save_findings = AsyncMock(
        side_effect=Exception("DB write error"),
    )

    workflow = AnalysisWorkflow(
        crew=mock_crew,
        findings_store=mock_findings_store,
    )

    state = WorkflowState(
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
        project_id="proj-001",
        files=[("app.py", "x = 1", "python")],
    )

    result = await workflow.run(state)
    assert result.error is not None
    assert "Persistence failed" in result.error
    assert len(result.findings) == 1  # findings still kept


@pytest.mark.asyncio
async def test_workflow_empty_files_list() -> None:
    """Workflow with no files returns empty findings and no error."""
    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(return_value=[])

    workflow = AnalysisWorkflow(crew=mock_crew)

    state = WorkflowState(
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
        project_id="proj-001",
        files=[],
    )

    result = await workflow.run(state)
    assert result.findings == []
    assert result.error is None
    mock_crew.analyze.assert_not_called()


@pytest.mark.asyncio
async def test_workflow_failed_files_tracked() -> None:
    """Failed files are tracked in state.failed_files; other findings kept."""
    call_count = {"n": 0}

    async def _analyze_side_effect(ctx):  # noqa: ANN001
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise RuntimeError("Parse error")
        return [_make_finding()]

    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(side_effect=_analyze_side_effect)

    workflow = AnalysisWorkflow(crew=mock_crew)

    state = WorkflowState(
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
        project_id="proj-001",
        files=[
            ("good1.py", "x = 1", "python"),
            ("bad.py", "y = 2", "python"),
            ("good2.py", "z = 3", "python"),
        ],
    )

    result = await workflow.run(state)
    assert result.failed_files == ["bad.py"]
    assert len(result.findings) == 2
    assert result.error is None  # not all-fail, so no error
