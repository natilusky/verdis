"""Unit tests for the multi-agent framework."""

from __future__ import annotations

import pytest

from nexus.agents.runner import AgentContext, AgentRunner
from nexus.models.finding import Finding


class DummyAgent(AgentRunner):
    """Minimal AgentRunner implementation for testing."""

    @property
    def name(self) -> str:
        return "dummy"

    @property
    def role(self) -> str:
        return "Dummy Agent"

    async def run(self, context: AgentContext) -> list[Finding]:
        return [
            Finding(
                file_path=context.file_path,
                line_start=1,
                line_end=1,
                severity="INFO",
                confidence="Possible",
                title="Dummy finding",
                description="Test",
                agent_name=self.name,
            )
        ]


@pytest.mark.asyncio()
async def test_agent_runner_contract() -> None:
    """AgentRunner subclass produces Finding objects with agent metadata."""
    agent = DummyAgent()
    ctx = AgentContext(
        file_path="test.py",
        code="print('hello')",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    findings = await agent.run(ctx)
    assert len(findings) == 1
    assert findings[0].agent_name == "dummy"
    assert findings[0].file_path == "test.py"


def test_agent_context_fields() -> None:
    """AgentContext holds required analysis context."""
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/project",
        session_id="s1",
        search_results=[],
    )
    assert ctx.file_path == "app.py"
    assert ctx.search_results == []


import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock


@pytest.mark.asyncio
async def test_cto_agent_produces_findings() -> None:
    """CTO agent parses LLM response into Finding objects."""
    from nexus.agents.cto import CTOAdvisor

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = json.dumps([
        {
            "file_path": "app.py",
            "line_start": 10,
            "line_end": 15,
            "severity": "MEDIUM",
            "confidence": "Likely",
            "title": "Missing input validation",
            "description": "User input not validated.",
            "evidence": "x = input()",
            "suggestion": "Add validation.",
            "rule_id": "ARCH001",
        }
    ])
    mock_response.tokens_per_second = 42.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    agent = CTOAdvisor(inference_engine=mock_inference, prompts_dir=Path("prompts"))
    ctx = AgentContext(
        file_path="app.py",
        code="x = input()",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    findings = await agent.run(ctx)

    assert len(findings) == 1
    assert findings[0].agent_name == "cto"
    assert findings[0].severity == "MEDIUM"
    assert findings[0].rule_id == "ARCH001"
    mock_inference.analyze.assert_called_once()


@pytest.mark.asyncio
async def test_cto_agent_handles_empty_response() -> None:
    """CTO agent returns empty list on invalid LLM response."""
    from nexus.agents.cto import CTOAdvisor

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = "I cannot analyze this code."
    mock_response.tokens_per_second = 0.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    agent = CTOAdvisor(inference_engine=mock_inference, prompts_dir=Path("prompts"))
    ctx = AgentContext(
        file_path="app.py",
        code="pass",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    findings = await agent.run(ctx)
    assert findings == []
