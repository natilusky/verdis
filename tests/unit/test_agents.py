"""Unit tests for the multi-agent framework."""

from __future__ import annotations

import pytest

from verdis.agents.runner import AgentContext, AgentRunner
from verdis.models.finding import Finding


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
    from verdis.agents.cto import CTOAdvisor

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
    from verdis.agents.cto import CTOAdvisor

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


# ---------------------------------------------------------------------------
# Edge-case tests
# ---------------------------------------------------------------------------

import asyncio


def _valid_finding_dict(**overrides: object) -> dict:
    """Return a minimal valid finding dict, with optional overrides."""
    base = {
        "file_path": "app.py",
        "line_start": 1,
        "line_end": 5,
        "severity": "MEDIUM",
        "confidence": "Likely",
        "title": "Test finding",
        "description": "A test description.",
        "evidence": "x = 1",
        "suggestion": "Refactor.",
        "rule_id": "TST001",
    }
    base.update(overrides)
    return base


def _make_prompt_dir(tmp_path: Path, filename: str) -> Path:
    """Create a temp prompts directory with a placeholder prompt file."""
    prompts = tmp_path / "prompts"
    prompts.mkdir(exist_ok=True)
    (prompts / filename).write_text("Prompt: {file_path} {language} {code_snippet} {project_context}")
    return prompts


@pytest.mark.asyncio
async def test_cto_agent_handles_think_blocks(tmp_path: Path) -> None:
    """CTO agent strips <think>...</think> blocks and parses the JSON after them."""
    from verdis.agents.cto import CTOAdvisor

    finding = _valid_finding_dict()
    raw = f"<think>Some internal reasoning here.</think>{json.dumps([finding])}"

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = raw
    mock_response.tokens_per_second = 10.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    prompts = _make_prompt_dir(tmp_path, "cto_advisor.md")
    agent = CTOAdvisor(inference_engine=mock_inference, prompts_dir=prompts)
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )

    findings = await agent.run(ctx)
    assert len(findings) == 1
    assert findings[0].title == "Test finding"


@pytest.mark.asyncio
async def test_cto_agent_handles_markdown_fences(tmp_path: Path) -> None:
    """CTO agent strips markdown code fences and parses the inner JSON."""
    from verdis.agents.cto import CTOAdvisor

    finding = _valid_finding_dict()
    raw = f"```json\n{json.dumps([finding])}\n```"

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = raw
    mock_response.tokens_per_second = 10.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    prompts = _make_prompt_dir(tmp_path, "cto_advisor.md")
    agent = CTOAdvisor(inference_engine=mock_inference, prompts_dir=prompts)
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )

    findings = await agent.run(ctx)
    assert len(findings) == 1
    assert findings[0].title == "Test finding"


@pytest.mark.asyncio
async def test_cto_agent_handles_partial_json(tmp_path: Path) -> None:
    """CTO agent uses bracket extraction when JSON is embedded in prose."""
    from verdis.agents.cto import CTOAdvisor

    finding = _valid_finding_dict()
    raw = f"Here are findings: {json.dumps([finding])} that's it"

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = raw
    mock_response.tokens_per_second = 10.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    prompts = _make_prompt_dir(tmp_path, "cto_advisor.md")
    agent = CTOAdvisor(inference_engine=mock_inference, prompts_dir=prompts)
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )

    findings = await agent.run(ctx)
    assert len(findings) == 1
    assert findings[0].title == "Test finding"


@pytest.mark.asyncio
async def test_secops_agent_multiple_cwe_ids(tmp_path: Path) -> None:
    """SecOps agent moves a valid CWE-xx id into metadata."""
    from verdis.agents.secops import SecOpsAdvisor

    finding = _valid_finding_dict(cwe_id="CWE-79")

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = json.dumps([finding])
    mock_response.tokens_per_second = 10.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    prompts = _make_prompt_dir(tmp_path, "secops_advisor.md")
    agent = SecOpsAdvisor(inference_engine=mock_inference, prompts_dir=prompts)
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )

    findings = await agent.run(ctx)
    assert len(findings) == 1
    assert findings[0].metadata["cwe_id"] == "CWE-79"


@pytest.mark.asyncio
async def test_qa_agent_empty_suggested_test(tmp_path: Path) -> None:
    """QA agent drops empty suggested_test instead of storing it in metadata."""
    from verdis.agents.qa import QAAdvisor

    finding = _valid_finding_dict(suggested_test="")

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = json.dumps([finding])
    mock_response.tokens_per_second = 10.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    prompts = _make_prompt_dir(tmp_path, "qa_advisor.md")
    agent = QAAdvisor(inference_engine=mock_inference, prompts_dir=prompts)
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )

    findings = await agent.run(ctx)
    assert len(findings) == 1
    assert "suggested_test" not in findings[0].metadata


@pytest.mark.asyncio
async def test_agent_llm_timeout(tmp_path: Path) -> None:
    """Agent returns empty list when the LLM call raises asyncio.TimeoutError."""
    from verdis.agents.cto import CTOAdvisor

    mock_inference = AsyncMock()
    mock_inference.analyze = AsyncMock(side_effect=asyncio.TimeoutError)

    prompts = _make_prompt_dir(tmp_path, "cto_advisor.md")
    agent = CTOAdvisor(inference_engine=mock_inference, prompts_dir=prompts)
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )

    findings = await agent.run(ctx)
    assert findings == []


@pytest.mark.asyncio
async def test_agent_llm_connection_error(tmp_path: Path) -> None:
    """Agent returns empty list when the LLM call raises ConnectionError."""
    from verdis.agents.cto import CTOAdvisor

    mock_inference = AsyncMock()
    mock_inference.analyze = AsyncMock(side_effect=ConnectionError("refused"))

    prompts = _make_prompt_dir(tmp_path, "cto_advisor.md")
    agent = CTOAdvisor(inference_engine=mock_inference, prompts_dir=prompts)
    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-001",
    )

    findings = await agent.run(ctx)
    assert findings == []


def test_agent_missing_prompt_file() -> None:
    """CTOAdvisor raises FileNotFoundError when prompts_dir lacks cto_advisor.md."""
    from verdis.agents.cto import CTOAdvisor

    mock_inference = AsyncMock()
    nonexistent = Path("/tmp/nonexistent_prompts_dir_xyz")  # noqa: S108

    with pytest.raises(FileNotFoundError, match="CTO prompt template not found"):
        CTOAdvisor(inference_engine=mock_inference, prompts_dir=nonexistent)
