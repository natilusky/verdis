"""LangGraph-based analysis workflow for the multi-agent pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from nexus.agents.crew import NexusCrew
    from nexus.agents.runner import AgentContext
    from nexus.db.repos.sqlite_store import SQLiteFindingsStore
    from nexus.models.finding import Finding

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


class AnalysisWorkflow:
    """Workflow: agents → consensus → persist.

    Orchestrates the multi-agent analysis pipeline using
    structured, observable execution with error routing.
    """

    def __init__(
        self,
        crew: NexusCrew,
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
        from nexus.agents.runner import AgentContext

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
                state.error = f"Analysis failed: {e}"
                return state

        state.findings = all_findings
        return state

    async def _node_persist(self, state: WorkflowState) -> WorkflowState:
        """Save findings to the database."""
        if self._findings_store is None or not state.findings:
            return state

        try:
            finding_dicts = [
                {
                    "file_path": f.file_path,
                    "rule_id": f.rule_id,
                    "severity": f.severity,
                    "confidence": f.confidence,
                    "title": f.title,
                    "description": f.description,
                    "evidence": f.evidence,
                    "suggestion": f.suggestion,
                    "agent_name": f.agent_name,
                    "line_start": f.line_start,
                    "line_end": f.line_end,
                    "fingerprint": f.fingerprint(),
                    "code_snippet": f.evidence,
                }
                for f in state.findings
            ]
            saved = await self._findings_store.save_findings(
                state.project_id, state.session_id, finding_dicts,
            )
            logger.info("workflow_findings_persisted", saved=saved)
        except Exception as e:
            logger.error("workflow_persist_error", error=str(e))
            state.error = f"Persistence failed: {e}"

        return state
