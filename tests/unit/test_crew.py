"""Unit tests for VerdisCrew orchestrator."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from verdis.agents.crew import VerdisCrew, parse_agent_names
from verdis.agents.runner import AgentContext
from verdis.models.finding import Finding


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
async def test_verdis_crew_runs_all_agents() -> None:
    """VerdisCrew runs all registered agents and applies consensus."""
    findings_a = [_make_finding("cto", "app.py", 10, "SEC001")]
    findings_b = [_make_finding("secops", "app.py", 10, "SEC001")]
    findings_c = [_make_finding("qa", "app.py", 50, "ERR001")]

    agent_a = _make_mock_agent("cto", findings_a)
    agent_b = _make_mock_agent("secops", findings_b)
    agent_c = _make_mock_agent("qa", findings_c)

    crew = VerdisCrew(agents=[agent_a, agent_b, agent_c])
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
async def test_verdis_crew_handles_agent_failure() -> None:
    """VerdisCrew continues if one agent fails."""
    good_agent = _make_mock_agent("cto", [_make_finding("cto", "app.py", 10, "GEN001")])
    bad_agent = _make_mock_agent("secops", [])
    bad_agent.run = AsyncMock(side_effect=RuntimeError("LLM timeout"))

    crew = VerdisCrew(agents=[good_agent, bad_agent])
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
async def test_verdis_crew_empty_agents() -> None:
    """VerdisCrew with no agents returns empty findings."""
    crew = VerdisCrew(agents=[])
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


@pytest.mark.asyncio
async def test_crew_timeout_on_slow_agent() -> None:
    """Agent that exceeds timeout is skipped; other agent's findings are kept."""
    slow_agent = _make_mock_agent("cto", [])
    slow_agent.run = AsyncMock(side_effect=asyncio.TimeoutError())

    fast_agent = _make_mock_agent("secops", [_make_finding("secops", "app.py", 20, "SEC002")])

    crew = VerdisCrew(agents=[slow_agent, fast_agent])
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    results = await crew.analyze(ctx)
    assert len(results) == 1
    assert results[0].agent_name == "secops"


@pytest.mark.asyncio
async def test_crew_all_agents_fail() -> None:
    """All agents raising RuntimeError results in empty findings."""
    agent_a = _make_mock_agent("cto", [])
    agent_a.run = AsyncMock(side_effect=RuntimeError("boom"))
    agent_b = _make_mock_agent("secops", [])
    agent_b.run = AsyncMock(side_effect=RuntimeError("crash"))

    crew = VerdisCrew(agents=[agent_a, agent_b])
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    results = await crew.analyze(ctx)
    assert results == []


@pytest.mark.asyncio
async def test_crew_findings_from_multiple_files() -> None:
    """Crew is stateless per call — separate analyze calls return separate results."""
    agent = _make_mock_agent("cto", [_make_finding("cto", "a.py", 1, "GEN001")])
    crew = VerdisCrew(agents=[agent])

    ctx1 = AgentContext(
        file_path="a.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    results1 = await crew.analyze(ctx1)

    # Reset mock to return different findings for the second call
    agent.run = AsyncMock(return_value=[_make_finding("cto", "b.py", 5, "GEN002")])

    ctx2 = AgentContext(
        file_path="b.py",
        code="y = 2",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )
    results2 = await crew.analyze(ctx2)

    assert len(results1) == 1
    assert results1[0].file_path == "a.py"
    assert len(results2) == 1
    assert results2[0].file_path == "b.py"


def test_parse_agent_names_whitespace() -> None:
    """Leading/trailing whitespace in agent names is stripped."""
    assert parse_agent_names(" cto , secops ") == ["cto", "secops"]


def test_parse_agent_names_case_insensitive() -> None:
    """Agent names are lowercased before validation."""
    assert parse_agent_names("CTO,SecOps") == ["cto", "secops"]
