"""Integration tests for the full analysis pipeline (workflow + consensus + DB)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from nexus.agents.crew import NexusCrew
from nexus.agents.cto import CTOAdvisor
from nexus.agents.runner import AgentContext, AgentRunner
from nexus.agents.secops import SecOpsAdvisor
from nexus.agents.workflow import AnalysisWorkflow, WorkflowState
from nexus.models.finding import Finding


def _mock_inference(response_json: str) -> MagicMock:
    """Create a mock InferenceEngine that returns a preset response."""
    mock = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = response_json
    mock_response.tokens_per_second = 42.0
    mock.analyze = AsyncMock(return_value=mock_response)
    return mock


_CTO_RESPONSE = json.dumps([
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
        "evidence": "f\"SELECT * FROM {table}\"",
        "suggestion": "Use parameterized queries.",
        "rule_id": "SEC001",
    },
])

_SECOPS_RESPONSE = json.dumps([
    {
        "file_path": "app.py",
        "line_start": 20,
        "line_end": 20,
        "severity": "CRITICAL",
        "confidence": "Verified",
        "title": "SQL injection vulnerability",
        "description": "User input in SQL string.",
        "evidence": "f\"SELECT * FROM {table}\"",
        "suggestion": "Use parameterized queries.",
        "rule_id": "SEC001",
        "cwe_id": "CWE-89",
    },
])


@pytest.mark.integration
@pytest.mark.asyncio
async def test_review_to_db_roundtrip() -> None:
    """Workflow with mock crew returns findings and persists them via store."""
    cto_inference = _mock_inference(_CTO_RESPONSE)
    prompts_dir = Path("prompts")
    cto = CTOAdvisor(inference_engine=cto_inference, prompts_dir=prompts_dir)
    crew = NexusCrew(agents=[cto])

    mock_store = AsyncMock()
    mock_store.save_findings = AsyncMock(return_value=2)

    workflow = AnalysisWorkflow(crew=crew, findings_store=mock_store)

    state = WorkflowState(
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-roundtrip",
        project_id="proj-roundtrip",
        files=[("app.py", "from db import query\nx = f'SELECT * FROM {table}'", "python")],
    )

    result = await workflow.run(state)

    assert result.error is None
    assert len(result.findings) == 2

    # Verify the dicts passed to store match what the crew returned
    mock_store.save_findings.assert_called_once()
    call_args = mock_store.save_findings.call_args
    finding_dicts = call_args[0][2]
    assert len(finding_dicts) == len(result.findings)

    returned_rule_ids = {f.rule_id for f in result.findings}
    persisted_rule_ids = {d["rule_id"] for d in finding_dicts}
    assert returned_rule_ids == persisted_rule_ids


@pytest.mark.integration
@pytest.mark.asyncio
async def test_consensus_persisted_to_db() -> None:
    """Two agents find SEC001 -> consensus=True persisted with agents_found_by."""
    cto_inference = _mock_inference(_CTO_RESPONSE)
    secops_inference = _mock_inference(_SECOPS_RESPONSE)
    prompts_dir = Path("prompts")

    cto = CTOAdvisor(inference_engine=cto_inference, prompts_dir=prompts_dir)
    secops = SecOpsAdvisor(inference_engine=secops_inference, prompts_dir=prompts_dir)
    crew = NexusCrew(agents=[cto, secops])

    ctx = AgentContext(
        file_path="app.py",
        code="from db import query\nx = f'SELECT * FROM {table}'",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-consensus-db",
    )

    # Step 1: crew.analyze() produces consensus
    findings = await crew.analyze(ctx)
    sec = [f for f in findings if f.rule_id == "SEC001"]
    assert len(sec) == 1
    assert sec[0].consensus is True
    assert set(sec[0].agents_found_by) == {"cto", "secops"}

    # Step 2: feed findings into workflow with mock store
    mock_store = AsyncMock()
    mock_store.save_findings = AsyncMock(return_value=len(findings))

    workflow = AnalysisWorkflow(crew=crew, findings_store=mock_store)

    state = WorkflowState(
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-consensus-db",
        project_id="proj-consensus-db",
        files=[("app.py", "from db import query\nx = f'SELECT * FROM {table}'", "python")],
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
    crew = NexusCrew(agents=[agent])

    search_results = [
        {"file": "utils.py", "snippet": "def helper(): ..."},
        {"file": "config.py", "snippet": "DB_URL = 'sqlite:///...'"},
    ]

    ctx = AgentContext(
        file_path="app.py",
        code="import utils",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-search",
        search_results=search_results,
    )

    findings = await crew.analyze(ctx)

    assert len(findings) == 1
    assert findings[0].rule_id == "TST001"

    # Verify the agent actually received the search results
    assert agent._received_context is not None
    assert len(agent._received_context.search_results) == 2
