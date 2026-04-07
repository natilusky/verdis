# pyright: reportReturnType=false, reportArgumentType=false, reportCallIssue=false, reportUnknownParameterType=false, reportUnknownVariableType=false, reportMissingTypeArgument=false, reportPrivateUsage=false
"""Memory repositories for agent episodic, semantic, and procedural memory."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from verdis.db.constants import MAX_MEMORY_SIZE
from verdis.db.engine import get_session
from verdis.db.models import (
    EpisodicMemory,
    ProceduralMemory,
    SemanticMemory,
    _uuid,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = structlog.get_logger(__name__)


class EpisodicMemoryRepo:
    """Session-scoped memory entries (what happened during a single analysis)."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save(
        self,
        agent_name: str,
        project_id: str,
        session_id: str,
        content: str,
    ) -> str:
        """Save an episodic memory entry. Returns the record ID.

        Args:
            agent_name: Name of the agent creating this memory.
            project_id: Project this memory belongs to.
            session_id: Analysis session that created this memory.
            content: Memory content.

        Returns:
            The record ID of the saved memory.

        Raises:
            ValueError: If content exceeds MAX_MEMORY_SIZE.
        """
        if len(content) > MAX_MEMORY_SIZE:
            raise ValueError(f"Memory content exceeds {MAX_MEMORY_SIZE} bytes")
        async with get_session(self._session_factory) as session:
            memory = EpisodicMemory(
                agent_name=agent_name,
                project_id=project_id,
                session_id=session_id,
                content=content,
            )
            session.add(memory)
            await session.flush()  # Assign default ID before reading it
            return memory.id

    async def get_by_session(
        self,
        session_id: str,
        *,
        agent_name: str | None = None,
    ) -> list[dict]:
        """Get episodic memories for a session, optionally filtered by agent.

        Args:
            session_id: The analysis session to retrieve memories for.
            agent_name: Optional filter by agent name.

        Returns:
            List of memory dictionaries.
        """
        async with get_session(self._session_factory) as session:
            stmt = select(EpisodicMemory).where(
                EpisodicMemory.session_id == session_id,
            )
            if agent_name is not None:
                stmt = stmt.where(EpisodicMemory.agent_name == agent_name)
            stmt = stmt.order_by(EpisodicMemory.created_at)

            result = await session.execute(stmt)
            memories = result.scalars().all()
            return [
                {
                    "id": m.id,
                    "agent_name": m.agent_name,
                    "content": m.content,
                    "created_at": m.created_at.isoformat(),
                }
                for m in memories
            ]

    async def delete(self, memory_id: str) -> bool:
        """Delete an episodic memory entry by ID.

        Args:
            memory_id: The ID of the memory to delete.

        Returns:
            True if the memory was found and deleted, False otherwise.
        """
        async with get_session(self._session_factory) as session:
            stmt = select(EpisodicMemory).where(EpisodicMemory.id == memory_id)
            result = await session.execute(stmt)
            memory = result.scalar_one_or_none()
            if memory is None:
                return False
            await session.delete(memory)
            return True


class SemanticMemoryRepo:
    """Persistent key-value facts learned by agents across sessions."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save(
        self,
        agent_name: str,
        project_id: str,
        key: str,
        value: str,
    ) -> str:
        """Save or update a semantic memory entry. Returns the record ID.

        Args:
            agent_name: Name of the agent owning this memory.
            project_id: Project this memory belongs to.
            key: Memory key.
            value: Memory value.

        Returns:
            The record ID of the saved memory.

        Raises:
            ValueError: If value exceeds MAX_MEMORY_SIZE.
        """
        if len(value) > MAX_MEMORY_SIZE:
            raise ValueError(f"Memory value exceeds {MAX_MEMORY_SIZE} bytes")
        async with get_session(self._session_factory) as session:
            now = datetime.now(tz=UTC)
            stmt = (
                sqlite_insert(SemanticMemory)
                .values(
                    id=_uuid(),
                    agent_name=agent_name,
                    project_id=project_id,
                    key=key,
                    value=value,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_update(
                    index_elements=["agent_name", "project_id", "key"],
                    set_={"value": value, "updated_at": now},
                )
            )
            await session.execute(stmt)
            # For UPSERT, we need to fetch the record to return its ID
            fetch_stmt = select(SemanticMemory.id).where(
                SemanticMemory.agent_name == agent_name,
                SemanticMemory.project_id == project_id,
                SemanticMemory.key == key,
            )
            fetch_result = await session.execute(fetch_stmt)
            return fetch_result.scalar_one()

    async def get(
        self,
        agent_name: str,
        project_id: str,
        key: str,
    ) -> str | None:
        """Get a single semantic memory value.

        Args:
            agent_name: The agent that owns this memory.
            project_id: The project this memory belongs to.
            key: The memory key.

        Returns:
            The memory value or None if not found.
        """
        async with get_session(self._session_factory) as session:
            stmt = select(SemanticMemory.value).where(
                SemanticMemory.agent_name == agent_name,
                SemanticMemory.project_id == project_id,
                SemanticMemory.key == key,
            )
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def get_all(
        self,
        agent_name: str,
        project_id: str,
    ) -> dict[str, str]:
        """Get all semantic memories for an agent on a project.

        Args:
            agent_name: The agent to retrieve memories for.
            project_id: The project to retrieve memories from.

        Returns:
            Dictionary mapping memory keys to values.
        """
        async with get_session(self._session_factory) as session:
            stmt = select(SemanticMemory.key, SemanticMemory.value).where(
                SemanticMemory.agent_name == agent_name,
                SemanticMemory.project_id == project_id,
            )
            result = await session.execute(stmt)
            return dict(result.all())


class ProceduralMemoryRepo:
    """Learned workflows with success rate tracking."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save(
        self,
        agent_name: str,
        workflow_name: str,
        steps: str,
        *,
        success_rate: float = 0.0,
    ) -> str:
        """Save a procedural memory entry. Returns the record ID.

        Args:
            agent_name: Name of the agent creating this workflow.
            workflow_name: Name of the workflow.
            steps: Step descriptions for the workflow.
            success_rate: Initial success rate (0.0 to 1.0).

        Returns:
            The record ID of the saved memory.

        Raises:
            ValueError: If steps exceed MAX_MEMORY_SIZE.
        """
        if len(steps) > MAX_MEMORY_SIZE:
            raise ValueError(f"Memory steps exceed {MAX_MEMORY_SIZE} bytes")
        async with get_session(self._session_factory) as session:
            memory = ProceduralMemory(
                agent_name=agent_name,
                workflow_name=workflow_name,
                steps=steps,
                success_rate=success_rate,
            )
            session.add(memory)
            await session.flush()  # Assign default ID before reading it
            return memory.id

    async def update_success_rate(
        self,
        memory_id: str,
        success_rate: float,
    ) -> None:
        """Update the success rate and last_used_at for a workflow.

        Args:
            memory_id: The memory record ID to update.
            success_rate: New success rate (0.0 to 1.0).
        """
        async with get_session(self._session_factory) as session:
            stmt = select(ProceduralMemory).where(ProceduralMemory.id == memory_id)
            result = await session.execute(stmt)
            memory = result.scalar_one_or_none()
            if memory is None:
                return
            memory.success_rate = success_rate
            memory.last_used_at = datetime.now(tz=UTC)

    async def get_by_agent(self, agent_name: str) -> list[dict]:
        """Get all workflows for an agent, ordered by success rate.

        Args:
            agent_name: The agent to retrieve workflows for.

        Returns:
            List of workflow dictionaries sorted by success rate (highest first).
        """
        async with get_session(self._session_factory) as session:
            stmt = (
                select(ProceduralMemory)
                .where(ProceduralMemory.agent_name == agent_name)
                .order_by(ProceduralMemory.success_rate.desc())
            )
            result = await session.execute(stmt)
            memories = result.scalars().all()
            return [
                {
                    "id": m.id,
                    "workflow_name": m.workflow_name,
                    "steps": m.steps,
                    "success_rate": m.success_rate,
                    "last_used_at": m.last_used_at.isoformat() if m.last_used_at else None,
                }
                for m in memories
            ]
