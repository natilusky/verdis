"""Integration test for multi-agent analysis pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from nexus.agents.crew import NexusCrew
from nexus.agents.cto import CTOAdvisor
from nexus.agents.memory import MemoryManager
from nexus.agents.qa import QAAdvisor
from nexus.agents.runner import AgentContext
from nexus.agents.secops import SecOpsAdvisor


def _mock_inference(response_json: str) -> MagicMock:
    """Create a mock InferenceEngine that returns a preset response."""
    mock = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = response_json
    mock_response.tokens_per_second = 42.0
    mock.analyze = AsyncMock(return_value=mock_response)
    return mock


# Preset LLM responses for each agent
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

_QA_RESPONSE = json.dumps([
    {
        "file_path": "app.py",
        "line_start": 30,
        "line_end": 35,
        "severity": "MEDIUM",
        "confidence": "Likely",
        "title": "Missing error handling",
        "description": "No exception handling for file I/O.",
        "evidence": "open(path).read()",
        "suggestion": "Add try/except.",
        "rule_id": "ERR001",
        "suggested_test": "test_file_not_found",
    },
])


@pytest.mark.integration
@pytest.mark.asyncio
async def test_multi_agent_analysis_with_consensus() -> None:
    """Full pipeline: 3 agents -> consensus -> merged findings."""
    cto_inference = _mock_inference(_CTO_RESPONSE)
    secops_inference = _mock_inference(_SECOPS_RESPONSE)
    qa_inference = _mock_inference(_QA_RESPONSE)

    prompts_dir = Path("prompts")
    cto = CTOAdvisor(inference_engine=cto_inference, prompts_dir=prompts_dir)
    secops = SecOpsAdvisor(inference_engine=secops_inference, prompts_dir=prompts_dir)
    qa = QAAdvisor(inference_engine=qa_inference, prompts_dir=prompts_dir)

    crew = NexusCrew(agents=[cto, secops, qa])

    ctx = AgentContext(
        file_path="app.py",
        code="from db import query\nx = f'SELECT * FROM {table}'\nopen(path).read()",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-integration",
    )

    findings = await crew.analyze(ctx)

    # CTO finds ARCH001@10, SEC001@20
    # SecOps finds SEC001@20 (same as CTO -> consensus)
    # QA finds ERR001@30
    # Expected: 3 findings (ARCH001, SEC001 merged, ERR001)
    assert len(findings) == 3

    # SEC001 should have consensus (CTO + SecOps both found it)
    sec_findings = [f for f in findings if f.rule_id == "SEC001"]
    assert len(sec_findings) == 1
    assert sec_findings[0].consensus is True
    assert len(sec_findings[0].agents_found_by) == 2
    assert set(sec_findings[0].agents_found_by) == {"cto", "secops"}

    # SEC001 should have highest severity from the group (CRITICAL from secops)
    assert sec_findings[0].severity == "CRITICAL"

    # Others should not have consensus
    non_sec = [f for f in findings if f.rule_id != "SEC001"]
    assert all(not f.consensus for f in non_sec)

    # All findings have the consensus field set
    assert all(isinstance(f.consensus, bool) for f in findings)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_single_agent_mode() -> None:
    """Single agent (CTO only) produces findings without consensus."""
    cto_inference = _mock_inference(_CTO_RESPONSE)

    prompts_dir = Path("prompts")
    cto = CTOAdvisor(inference_engine=cto_inference, prompts_dir=prompts_dir)

    crew = NexusCrew(agents=[cto])

    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",  # noqa: S108
        session_id="sess-single",
    )

    findings = await crew.analyze(ctx)

    assert len(findings) == 2
    # No consensus possible with single agent
    assert all(not f.consensus for f in findings)
    assert all(f.agents_found_by == ["cto"] for f in findings)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_multi_agent_with_memory() -> None:
    """Verify memory persistence after multi-agent analysis."""
    mock_episodic = MagicMock()
    mock_episodic.save = AsyncMock(return_value="mem-001")
    mock_semantic = MagicMock()
    mock_semantic.save = AsyncMock(return_value="smem-001")
    mock_semantic.get_all = AsyncMock(return_value={"pattern": "uses asyncio"})

    mgr = MemoryManager(episodic_repo=mock_episodic, semantic_repo=mock_semantic)

    from nexus.models.finding import Finding

    findings = [
        Finding(
            file_path="app.py",
            line_start=10,
            line_end=15,
            severity="HIGH",
            confidence="Verified",
            title="SQL injection",
            description="String formatting in query.",
            agent_name="cto",
            rule_id="SEC001",
        )
    ]

    await mgr.save_episodic("cto", "proj-001", "sess-001", findings)
    mock_episodic.save.assert_called_once()

    memories = await mgr.recall_semantic("cto", "proj-001")
    assert "pattern" in memories
