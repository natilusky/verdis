"""Unit tests for SecOps and QA advisor agents."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from verdis.agents.runner import AgentContext


@pytest.mark.asyncio
async def test_secops_agent_produces_findings() -> None:
    """SecOps agent parses findings with CWE IDs."""
    from verdis.agents.secops import SecOpsAdvisor

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = json.dumps(
        [
            {
                "file_path": "app.py",
                "line_start": 5,
                "line_end": 5,
                "severity": "CRITICAL",
                "confidence": "Verified",
                "title": "SQL injection",
                "description": "String formatting in SQL query.",
                "evidence": 'f"SELECT * FROM {table}"',
                "suggestion": "Use parameterized queries.",
                "rule_id": "SEC001",
                "cwe_id": "CWE-89",
            }
        ]
    )
    mock_response.tokens_per_second = 35.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    agent = SecOpsAdvisor(inference_engine=mock_inference, prompts_dir=Path("prompts"))
    ctx = AgentContext(
        file_path="app.py",
        code="cursor.execute(f'SELECT * FROM {table}')",
        language="python",
        project_path="/tmp/test",
        session_id="sess-001",
    )
    findings = await agent.run(ctx)
    assert len(findings) == 1
    assert findings[0].agent_name == "secops"
    assert findings[0].severity == "CRITICAL"
    assert findings[0].metadata.get("cwe_id") == "CWE-89"


@pytest.mark.asyncio
async def test_secops_handles_invalid_cwe() -> None:
    """SecOps agent skips invalid CWE IDs."""
    from verdis.agents.secops import SecOpsAdvisor

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = json.dumps(
        [
            {
                "file_path": "app.py",
                "line_start": 5,
                "line_end": 5,
                "severity": "HIGH",
                "confidence": "Likely",
                "title": "Hardcoded secret",
                "description": "Password in source code.",
                "evidence": "password = 'abc123'",
                "suggestion": "Use environment variables.",
                "rule_id": "SEC002",
                "cwe_id": "not-a-cwe",
            }
        ]
    )
    mock_response.tokens_per_second = 30.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    agent = SecOpsAdvisor(inference_engine=mock_inference, prompts_dir=Path("prompts"))
    ctx = AgentContext(
        file_path="app.py",
        code="password = 'abc123'",
        language="python",
        project_path="/tmp/test",
        session_id="sess-001",
    )
    findings = await agent.run(ctx)
    assert len(findings) == 1
    # Invalid CWE ID should NOT be in metadata
    assert "cwe_id" not in findings[0].metadata


@pytest.mark.asyncio
async def test_qa_agent_produces_findings() -> None:
    """QA agent parses findings with suggested tests."""
    from verdis.agents.qa import QAAdvisor

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = json.dumps(
        [
            {
                "file_path": "handler.py",
                "line_start": 20,
                "line_end": 25,
                "severity": "MEDIUM",
                "confidence": "Likely",
                "title": "Missing error handling for file read",
                "description": "No exception handling around file I/O.",
                "evidence": "data = open(path).read()",
                "suggestion": "Add try/except for FileNotFoundError.",
                "rule_id": "ERR001",
                "suggested_test": "test_read_missing_file_raises_error",
            }
        ]
    )
    mock_response.tokens_per_second = 40.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    agent = QAAdvisor(inference_engine=mock_inference, prompts_dir=Path("prompts"))
    ctx = AgentContext(
        file_path="handler.py",
        code="data = open(path).read()",
        language="python",
        project_path="/tmp/test",
        session_id="sess-001",
    )
    findings = await agent.run(ctx)
    assert len(findings) == 1
    assert findings[0].agent_name == "qa"
    assert findings[0].metadata.get("suggested_test") == "test_read_missing_file_raises_error"


@pytest.mark.asyncio
async def test_qa_handles_empty_response() -> None:
    """QA agent returns empty list on non-JSON response."""
    from verdis.agents.qa import QAAdvisor

    mock_inference = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = "No issues found."
    mock_response.tokens_per_second = 0.0
    mock_inference.analyze = AsyncMock(return_value=mock_response)

    agent = QAAdvisor(inference_engine=mock_inference, prompts_dir=Path("prompts"))
    ctx = AgentContext(
        file_path="app.py",
        code="pass",
        language="python",
        project_path="/tmp/test",
        session_id="sess-001",
    )
    findings = await agent.run(ctx)
    assert findings == []
