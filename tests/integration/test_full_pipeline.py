"""Integration tests for the full analysis pipeline (workflow + consensus + DB)."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from verdis.agents.crew import VerdisCrew
from verdis.agents.runner import AgentContext, AgentRunner
from verdis.agents.workflow import AnalysisWorkflow, WorkflowState
from verdis.models.finding import Finding


def _mock_inference(response_json: str) -> MagicMock:
    """Create a mock InferenceEngine that returns a preset response."""
    mock = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = response_json
    mock_response.tokens_per_second = 42.0
    mock.analyze = AsyncMock(return_value=mock_response)
    return mock


_CTO_RESPONSE = json.dumps(
    [
        {
            "file_path": "app.py",
            "line_start": 10,
            "line_end": 15,
            "severity": "MEDIUM",
            "confidence": "Likely",
            "title": "Tight coupling between modules",
            "description": "Direct import creates tight coupling.",
            "evidence": "from db import query",
            "suggestion": "Use dependency injection.",
            "rule_id": "ARCH001",
        },
        {
            "file_path": "app.py",
            "line_start": 20,
            "line_end": 20,
            "severity": "HIGH",
            "confidence": "Verified",
            "title": "SQL injection risk",
            "description": "String formatting in query.",
            "evidence": 'f"SELECT * FROM {table}"',
            "suggestion": "Use parameterized queries.",
            "rule_id": "SEC001",
        },
    ]
)

_SECOPS_RESPONSE = json.dumps(
    [
        {
            "file_path": "app.py",
            "line_start": 20,
            "line_end": 20,
            "severity": "CRITICAL",
            "confidence": "Verified",
            "title": "SQL injection vulnerability",
            "description": "User input in SQL string.",
            "evidence": 'f"SELECT * FROM {table}"',
            "suggestion": "Use parameterized queries.",
            "rule_id": "SEC001",
            "cwe_id": "CWE-89",
        },
    ]
)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_review_to_db_roundtrip() -> None:
    """Workflow with mock crew returns findings and persists them via store."""
    preset_findings = [
        Finding(
            file_path="app.py",
            line_start=10,
            line_end=15,
            severity="MEDIUM",
            confidence="Likely",
            title="Tight coupling",
            description="Direct import.",
            rule_id="ARCH001",
            agent_name="cto",
            agents_found_by=["cto"],
        ),
        Finding(
            file_path="app.py",
            line_start=20,
            line_end=20,
            severity="HIGH",
            confidence="Verified",
            title="SQL injection risk",
            description="String formatting.",
            rule_id="SEC001",
            agent_name="cto",
            agents_found_by=["cto"],
        ),
    ]

    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(return_value=preset_findings)

    mock_store = AsyncMock()
    mock_store.save_findings = AsyncMock(return_value=2)

    workflow = AnalysisWorkflow(crew=mock_crew, findings_store=mock_store)

    state = WorkflowState(
        project_path="/tmp/test",
        session_id="sess-roundtrip",
        project_id="proj-roundtrip",
        files=[("app.py", "x = 1", "python")],
    )

    result = await workflow.run(state)

    assert result.error is None
    assert len(result.findings) == 2

    mock_store.save_findings.assert_called_once()
    finding_dicts = mock_store.save_findings.call_args[0][2]
    assert len(finding_dicts) == 2

    persisted_rule_ids = {d["rule_id"] for d in finding_dicts}
    assert persisted_rule_ids == {"ARCH001", "SEC001"}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_consensus_persisted_to_db() -> None:
    """Two agents find SEC001 -> consensus=True persisted with agents_found_by."""
    # Pre-build consensus findings (as if crew.analyze already ran)
    consensus_findings = [
        Finding(
            file_path="app.py",
            line_start=10,
            line_end=15,
            severity="MEDIUM",
            confidence="Likely",
            title="Tight coupling",
            description="Direct import.",
            rule_id="ARCH001",
            agent_name="cto",
            agents_found_by=["cto"],
            consensus=False,
        ),
        Finding(
            file_path="app.py",
            line_start=20,
            line_end=20,
            severity="CRITICAL",
            confidence="Verified",
            title="SQL injection vulnerability",
            description="User input in SQL string.",
            rule_id="SEC001",
            agent_name="secops",
            agents_found_by=["cto", "secops"],
            consensus=True,
        ),
    ]

    mock_crew = MagicMock()
    mock_crew.analyze = AsyncMock(return_value=consensus_findings)

    mock_store = AsyncMock()
    mock_store.save_findings = AsyncMock(return_value=len(consensus_findings))

    workflow = AnalysisWorkflow(crew=mock_crew, findings_store=mock_store)

    state = WorkflowState(
        project_path="/tmp/test",
        session_id="sess-consensus-db",
        project_id="proj-consensus-db",
        files=[("app.py", "x = 1", "python")],
    )

    result = await workflow.run(state)
    assert result.error is None

    mock_store.save_findings.assert_called_once()
    persisted_dicts = mock_store.save_findings.call_args[0][2]

    sec_dicts = [d for d in persisted_dicts if d["rule_id"] == "SEC001"]
    assert len(sec_dicts) == 1
    assert sec_dicts[0]["consensus"] is True
    assert set(sec_dicts[0]["agents_found_by"]) == {"cto", "secops"}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_review_with_search_context() -> None:
    """Agents receive search_results from AgentContext."""

    class _SearchAwareAgent(AgentRunner):
        """Stub agent that asserts search_results is populated."""

        def __init__(self) -> None:
            self._received_context: AgentContext | None = None

        @property
        def name(self) -> str:
            return "search_checker"

        @property
        def role(self) -> str:
            return "Search context verifier"

        async def run(self, context: AgentContext) -> list[Finding]:
            self._received_context = context
            assert context.search_results, "search_results must be non-empty"
            return [
                Finding(
                    file_path=context.file_path,
                    line_start=1,
                    line_end=1,
                    severity="LOW",
                    confidence="Possible",
                    title="Stub finding with search context",
                    description="Verified search context was available.",
                    agent_name=self.name,
                    rule_id="TST001",
                )
            ]

    agent = _SearchAwareAgent()
    crew = VerdisCrew(agents=[agent])

    search_results = [
        {"file": "utils.py", "snippet": "def helper(): ..."},
        {"file": "config.py", "snippet": "DB_URL = 'sqlite:///...'"},
    ]

    ctx = AgentContext(
        file_path="app.py",
        code="import utils",
        language="python",
        project_path="/tmp/test",
        session_id="sess-search",
        search_results=search_results,
    )

    findings = await crew.analyze(ctx)

    assert len(findings) == 1
    assert findings[0].rule_id == "TST001"

    # Verify the agent actually received the search results
    assert agent._received_context is not None
    assert len(agent._received_context.search_results) == 2
