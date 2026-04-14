"""Integration test for multi-agent analysis pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from verdis.agents.crew import VerdisCrew
from verdis.agents.cto import CTOAdvisor
from verdis.agents.memory import MemoryManager
from verdis.agents.qa import QAAdvisor
from verdis.agents.runner import AgentContext
from verdis.agents.secops import SecOpsAdvisor


def _mock_inference(response_json: str) -> MagicMock:
    """Create a mock InferenceEngine that returns a preset response."""
    mock = AsyncMock()
    mock_response = MagicMock()
    mock_response.response = response_json
    mock_response.tokens_per_second = 42.0
    mock.analyze = AsyncMock(return_value=mock_response)
    return mock


# Preset LLM responses for each agent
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

_QA_RESPONSE = json.dumps(
    [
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
    ]
)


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

    crew = VerdisCrew(agents=[cto, secops, qa])

    ctx = AgentContext(
        file_path="app.py",
        code="from db import query\nx = f'SELECT * FROM {table}'\nopen(path).read()",
        language="python",
        project_path="/tmp/test",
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

    crew = VerdisCrew(agents=[cto])

    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",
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

    from verdis.models.finding import Finding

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


@pytest.mark.integration
@pytest.mark.asyncio
async def test_two_agent_subset() -> None:
    """CTO + SecOps subset: SEC001 has consensus, ERR001 absent."""
    cto_inference = _mock_inference(_CTO_RESPONSE)
    secops_inference = _mock_inference(_SECOPS_RESPONSE)

    prompts_dir = Path("prompts")
    cto = CTOAdvisor(inference_engine=cto_inference, prompts_dir=prompts_dir)
    secops = SecOpsAdvisor(inference_engine=secops_inference, prompts_dir=prompts_dir)

    crew = VerdisCrew(agents=[cto, secops])

    ctx = AgentContext(
        file_path="app.py",
        code="from db import query\nx = f'SELECT * FROM {table}'",
        language="python",
        project_path="/tmp/test",
        session_id="sess-subset",
    )

    findings = await crew.analyze(ctx)

    # Should get ARCH001 (CTO only) + SEC001 (CTO + SecOps merged)
    assert len(findings) == 2

    sec = [f for f in findings if f.rule_id == "SEC001"]
    assert len(sec) == 1
    assert sec[0].consensus is True
    assert set(sec[0].agents_found_by) == {"cto", "secops"}

    # ERR001 should NOT appear (QA not included)
    assert not any(f.rule_id == "ERR001" for f in findings)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_agent_failure_partial_results() -> None:
    """One agent raises RuntimeError; remaining agents still produce findings."""
    cto_inference = _mock_inference(_CTO_RESPONSE)
    qa_inference = _mock_inference(_QA_RESPONSE)

    prompts_dir = Path("prompts")
    cto = CTOAdvisor(inference_engine=cto_inference, prompts_dir=prompts_dir)
    qa = QAAdvisor(inference_engine=qa_inference, prompts_dir=prompts_dir)

    # Create a fake secops that always blows up
    failing_secops = MagicMock(spec=SecOpsAdvisor)
    failing_secops.name = "secops"
    failing_secops.run = AsyncMock(side_effect=RuntimeError("LLM timeout"))

    crew = VerdisCrew(agents=[cto, failing_secops, qa])

    ctx = AgentContext(
        file_path="app.py",
        code="x = 1",
        language="python",
        project_path="/tmp/test",
        session_id="sess-fail",
    )

    findings = await crew.analyze(ctx)

    # CTO produces ARCH001 + SEC001, QA produces ERR001 -> 3 findings
    assert len(findings) == 3
    rule_ids = {f.rule_id for f in findings}
    assert rule_ids == {"ARCH001", "SEC001", "ERR001"}

    # SEC001 only from CTO (secops failed), so no consensus
    sec = [f for f in findings if f.rule_id == "SEC001"]
    assert len(sec) == 1
    assert sec[0].consensus is False
    assert sec[0].agents_found_by == ["cto"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_workflow_with_mock_db() -> None:
    """AnalysisWorkflow persists findings via findings_store."""
    from verdis.agents.workflow import AnalysisWorkflow, WorkflowState

    # Build a crew that returns deterministic findings
    cto_inference = _mock_inference(_CTO_RESPONSE)
    prompts_dir = Path("prompts")
    cto = CTOAdvisor(inference_engine=cto_inference, prompts_dir=prompts_dir)
    crew = VerdisCrew(agents=[cto])

    mock_store = AsyncMock()
    mock_store.save_findings = AsyncMock(return_value=2)

    workflow = AnalysisWorkflow(crew=crew, findings_store=mock_store)

    state = WorkflowState(
        project_path="/tmp/test",
        session_id="sess-wf",
        project_id="proj-wf",
        files=[("app.py", "from db import query\nx = f'SELECT * FROM {table}'", "python")],
    )

    result = await workflow.run(state)

    assert result.error is None
    assert len(result.findings) == 2

    mock_store.save_findings.assert_called_once()
    call_args = mock_store.save_findings.call_args
    assert call_args[0][0] == "proj-wf"
    assert call_args[0][1] == "sess-wf"
    finding_dicts = call_args[0][2]
    assert len(finding_dicts) == 2
    assert all("fingerprint" in d for d in finding_dicts)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_memory_persistence_across_runs() -> None:
    """Save episodic memory, then recall semantic memory across two calls."""
    mock_episodic = MagicMock()
    mock_episodic.save = AsyncMock(return_value="mem-002")
    mock_semantic = MagicMock()
    mock_semantic.save = AsyncMock(return_value="smem-002")
    mock_semantic.get_all = AsyncMock(return_value={"arch_pattern": "uses DI"})

    mgr = MemoryManager(episodic_repo=mock_episodic, semantic_repo=mock_semantic)

    from verdis.models.finding import Finding

    findings = [
        Finding(
            file_path="app.py",
            line_start=10,
            line_end=15,
            severity="HIGH",
            confidence="Verified",
            title="Tight coupling",
            description="Direct import creates tight coupling.",
            agent_name="cto",
            rule_id="ARCH001",
        )
    ]

    # First call: save episodic
    mem_id = await mgr.save_episodic("cto", "proj-002", "sess-002", findings)
    assert mem_id == "mem-002"
    mock_episodic.save.assert_called_once()

    # Second call: save semantic + recall
    await mgr.save_semantic("cto", "proj-002", "arch_pattern", "uses DI")
    mock_semantic.save.assert_called_once()

    recalled = await mgr.recall_semantic("cto", "proj-002")
    assert recalled == {"arch_pattern": "uses DI"}
    mock_semantic.get_all.assert_called_once_with(agent_name="cto", project_id="proj-002")
