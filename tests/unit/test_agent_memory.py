"""Unit tests for agent memory manager."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from nexus.agents.memory import MemoryManager
from nexus.models.finding import Finding


def _make_finding(agent: str = "cto") -> Finding:
    return Finding(
        file_path="app.py",
        line_start=10,
        line_end=15,
        severity="MEDIUM",
        confidence="Likely",
        title="Test issue",
        description="A test finding.",
        agent_name=agent,
        rule_id="GEN001",
    )


@pytest.mark.asyncio
async def test_save_episodic_memory() -> None:
    """MemoryManager saves findings as episodic memory."""
    mock_episodic_repo = MagicMock()
    mock_episodic_repo.save = AsyncMock(return_value="mem-001")

    mgr = MemoryManager(
        episodic_repo=mock_episodic_repo,
        semantic_repo=MagicMock(),
    )

    findings = [_make_finding("cto"), _make_finding("secops")]
    await mgr.save_episodic(
        agent_name="cto",
        project_id="proj-001",
        session_id="sess-001",
        findings=findings,
    )

    mock_episodic_repo.save.assert_called_once()
    call_args = mock_episodic_repo.save.call_args
    content = json.loads(call_args.kwargs["content"])
    assert content["findings_count"] == 2


@pytest.mark.asyncio
async def test_save_semantic_memory() -> None:
    """MemoryManager stores learned patterns in semantic memory."""
    mock_semantic_repo = MagicMock()
    mock_semantic_repo.save = AsyncMock(return_value="smem-001")

    mgr = MemoryManager(
        episodic_repo=MagicMock(),
        semantic_repo=mock_semantic_repo,
    )

    await mgr.save_semantic(
        agent_name="secops",
        project_id="proj-001",
        key="common_pattern",
        value="Uses asyncio throughout",
    )

    mock_semantic_repo.save.assert_called_once_with(
        agent_name="secops",
        project_id="proj-001",
        key="common_pattern",
        value="Uses asyncio throughout",
    )


@pytest.mark.asyncio
async def test_recall_semantic_memory() -> None:
    """MemoryManager retrieves semantic memories for an agent."""
    mock_semantic_repo = MagicMock()
    mock_semantic_repo.get_all = AsyncMock(
        return_value={"pattern_1": "Uses asyncio", "pattern_2": "No wildcard imports"}
    )

    mgr = MemoryManager(
        episodic_repo=MagicMock(),
        semantic_repo=mock_semantic_repo,
    )

    memories = await mgr.recall_semantic(agent_name="cto", project_id="proj-001")
    assert len(memories) == 2
    assert "pattern_1" in memories


@pytest.mark.asyncio
async def test_eviction_removes_old_memories() -> None:
    """MemoryManager evicts episodic memories older than max_age_days."""
    old_memory = {
        "id": "mem-old",
        "agent_name": "cto",
        "content": json.dumps({"findings_count": 1}),
        "created_at": (datetime.now(tz=timezone.utc) - timedelta(days=45)).isoformat(),
    }
    recent_memory = {
        "id": "mem-new",
        "agent_name": "cto",
        "content": json.dumps({"findings_count": 2}),
        "created_at": datetime.now(tz=timezone.utc).isoformat(),
    }

    mock_episodic_repo = MagicMock()
    mock_episodic_repo.get_by_session = AsyncMock(return_value=[old_memory, recent_memory])
    mock_episodic_repo.delete = AsyncMock()

    mgr = MemoryManager(
        episodic_repo=mock_episodic_repo,
        semantic_repo=MagicMock(),
        max_age_days=30,
    )

    evicted = await mgr.evict_old_memories(session_id="sess-001")
    assert evicted == 1
    mock_episodic_repo.delete.assert_called_once_with("mem-old")
