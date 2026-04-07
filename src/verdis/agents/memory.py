# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownArgumentType=false
"""Agent memory manager wrapping existing DB memory repositories."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.db.repos.memory_repo import EpisodicMemoryRepo, SemanticMemoryRepo
    from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)


class MemoryManager:
    """High-level interface for agent memory operations.

    Wraps EpisodicMemoryRepo and SemanticMemoryRepo to provide
    save, recall, and eviction for multi-agent analysis.
    """

    def __init__(
        self,
        episodic_repo: EpisodicMemoryRepo,
        semantic_repo: SemanticMemoryRepo,
        max_age_days: int = 30,
    ) -> None:
        self._episodic = episodic_repo
        self._semantic = semantic_repo
        self.max_age_days = max_age_days

    async def save_episodic(
        self,
        agent_name: str,
        project_id: str,
        session_id: str,
        findings: list[Finding],
    ) -> str:
        """Save analysis findings as episodic memory.

        Args:
            agent_name: The agent that produced these findings.
            project_id: The project analyzed.
            session_id: The analysis session.
            findings: Findings to remember.

        Returns:
            The memory record ID.
        """
        content = json.dumps(
            {
                "agent_name": agent_name,
                "findings_count": len(findings),
                "severities": [f.severity for f in findings],
                "rule_ids": list({f.rule_id for f in findings}),
                "files": list({f.file_path for f in findings}),
            }
        )

        memory_id = await self._episodic.save(
            agent_name=agent_name,
            project_id=project_id,
            session_id=session_id,
            content=content,
        )

        logger.info(
            "episodic_memory_saved",
            agent=agent_name,
            findings_count=len(findings),
            memory_id=memory_id,
        )
        return memory_id

    async def save_semantic(
        self,
        agent_name: str,
        project_id: str,
        key: str,
        value: str,
    ) -> str:
        """Save a learned pattern or fact as semantic memory."""
        return await self._semantic.save(
            agent_name=agent_name,
            project_id=project_id,
            key=key,
            value=value,
        )

    async def recall_semantic(
        self,
        agent_name: str,
        project_id: str,
    ) -> dict[str, str]:
        """Recall all semantic memories for an agent on a project."""
        return await self._semantic.get_all(
            agent_name=agent_name,
            project_id=project_id,
        )

    async def evict_old_memories(self, session_id: str) -> int:
        """Remove episodic memories older than max_age_days.

        Args:
            session_id: The session to check for old memories.

        Returns:
            Number of evicted memories.
        """
        cutoff = datetime.now(tz=UTC) - timedelta(days=self.max_age_days)
        memories = await self._episodic.get_by_session(session_id)

        evicted = 0
        for mem in memories:
            created = datetime.fromisoformat(mem["created_at"])
            if created.tzinfo is None:
                created = created.replace(tzinfo=UTC)
            if created < cutoff:
                await self._episodic.delete(mem["id"])
                evicted += 1

        if evicted:
            logger.info("memories_evicted", count=evicted, session_id=session_id)

        return evicted
