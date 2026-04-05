"""Unit tests for NexusCrew orchestrator."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from nexus.agents.crew import NexusCrew, parse_agent_names
from nexus.agents.runner import AgentContext
from nexus.models.finding import Finding


def _make_finding(
    agent: str, file_path: str = "app.py", line: int = 10, rule_id: str = "GEN001",
) -> Finding:
    return Finding(
        file_path=file_path,
        line_start=line,
        line_end=line + 5,
        severity="MEDIUM",
        confidence="Likely",
        title=f"Issue from {agent}",
        description="Test finding.",
        agent_name=agent,
        rule_id=rule_id,
    )


def _make_mock_agent(name: str, findings: list[Finding]) -> MagicMock:
    agent = MagicMock()
    agent.name = name
    agent.role = f"{name} agent"
    agent.run = AsyncMock(return_value=findings)
    return agent


@pytest.mark.asyncio
async def test_nexus_crew_runs_all_agents() -> None:
    """NexusCrew runs all registered agents and applies consensus."""
    findings_a = [_make_finding("cto", "app.py", 10, "SEC001")]
    findings_b = [_make_finding("secops", "app.py", 10, "SEC001")]
    findings_c = [_make_finding("qa", "app.py", 50, "ERR001")]

    agent_a = _make_mock_agent("cto", findings_a)
    agent_b = _make_mock_agent("secops", findings_b)
    agent_c = _make_mock_agent("qa", findings_c)

    crew = NexusCrew(agents=[agent_a, agent_b, agent_c])
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    results = await crew.analyze(ctx)

    # SEC001 from cto+secops merged into 1, ERR001 from qa = 1 → total 2
    assert len(results) == 2
    consensus_results = [f for f in results if f.consensus]
    assert len(consensus_results) == 1


@pytest.mark.asyncio
async def test_nexus_crew_handles_agent_failure() -> None:
    """NexusCrew continues if one agent fails."""
    good_agent = _make_mock_agent("cto", [_make_finding("cto", "app.py", 10, "GEN001")])
    bad_agent = _make_mock_agent("secops", [])
    bad_agent.run = AsyncMock(side_effect=RuntimeError("LLM timeout"))

    crew = NexusCrew(agents=[good_agent, bad_agent])
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    results = await crew.analyze(ctx)
    assert len(results) == 1


@pytest.mark.asyncio
async def test_nexus_crew_empty_agents() -> None:
    """NexusCrew with no agents returns empty findings."""
    crew = NexusCrew(agents=[])
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    results = await crew.analyze(ctx)
    assert results == []


def test_parse_agent_names() -> None:
    """Parse comma-separated agent names from --agents flag."""
    assert parse_agent_names("cto,secops,qa") == ["cto", "secops", "qa"]
    assert parse_agent_names("cto") == ["cto"]
    assert parse_agent_names("cto,secops") == ["cto", "secops"]


def test_parse_agent_names_rejects_unknown() -> None:
    """Unknown agent names raise ValueError."""
    with pytest.raises(ValueError, match="Unknown agent"):
        parse_agent_names("cto,unknown_agent")
