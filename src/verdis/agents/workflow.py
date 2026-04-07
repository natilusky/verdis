# pyright: reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false
"""Analysis workflow for the multi-agent pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.agents.crew import VerdisCrew
    from verdis.db.repos.sqlite_store import SQLiteFindingsStore
    from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)


@dataclass
class WorkflowState:
    """State object passed through the workflow pipeline.

    Accumulates findings and error information as it flows
    through pipeline nodes.
    """

    project_path: str
    session_id: str
    project_id: str
    files: list[tuple[str, str, str]]  # (file_path, code, language)
    findings: list[Finding] = field(default_factory=list)
    error: str | None = None
    failed_files: list[str] = field(default_factory=list)


class AnalysisWorkflow:
    """Workflow: agents → consensus → persist.

    Orchestrates the multi-agent analysis pipeline with
    per-file error isolation and optional DB persistence.
    """

    def __init__(
        self,
        crew: VerdisCrew,
        findings_store: SQLiteFindingsStore | None = None,
    ) -> None:
        self._crew = crew
        self._findings_store = findings_store

    async def run(self, state: WorkflowState) -> WorkflowState:
        """Execute the full analysis workflow.

        Pipeline: analyze all files → persist findings

        Args:
            state: Initial workflow state with files to analyze.

        Returns:
            Updated state with findings and any errors.
        """
        state = await self._node_analyze(state)
        if state.error is None and state.findings:
            state = await self._node_persist(state)
        return state

    async def _node_analyze(self, state: WorkflowState) -> WorkflowState:
        """Run multi-agent analysis on all files."""
        from verdis.agents.runner import AgentContext

        all_findings: list[Finding] = []

        for file_path, code, language in state.files:
            ctx = AgentContext(
                file_path=file_path,
                code=code,
                language=language,
                project_path=state.project_path,
                session_id=state.session_id,
            )
            try:
                findings = await self._crew.analyze(ctx)
                all_findings.extend(findings)
            except Exception as e:
                logger.error("workflow_analyze_error", file=file_path, error=str(e))
                state.failed_files.append(file_path)

        state.findings = all_findings
        if state.failed_files and not all_findings:
            state.error = f"All {len(state.failed_files)} file(s) failed analysis"
        return state

    async def _node_persist(self, state: WorkflowState) -> WorkflowState:
        """Save findings to the database."""
        if self._findings_store is None or not state.findings:
            return state

        try:
            finding_dicts = [
                {**f.to_dict(), "fingerprint": f.fingerprint()} for f in state.findings
            ]
            saved = await self._findings_store.save_findings(
                state.project_id,
                state.session_id,
                finding_dicts,
            )
            logger.info("workflow_findings_persisted", saved=saved)
        except Exception as e:
            logger.error("workflow_persist_error", error=str(e))
            state.error = f"Persistence failed: {e}"

        return state
