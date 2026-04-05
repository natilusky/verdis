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
