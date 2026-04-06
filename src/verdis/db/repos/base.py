# pyright: reportUnknownParameterType=false, reportMissingParameterType=false, reportMissingTypeArgument=false
"""Abstract repository interfaces and supporting data models.

Defines the contracts that all persistence implementations must follow.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime  # noqa: TCH003

from pydantic import BaseModel, Field

from verdis.db.models import FindingState, Severity  # noqa: TCH001

# ---------------------------------------------------------------------------
# Input Validation Models
# ---------------------------------------------------------------------------


class FindingInput(BaseModel):
    """Validated input for a finding from LLM output."""

    file_path: str = Field(default="unknown", max_length=1024)
    title: str = Field(default="Untitled", min_length=1, max_length=500)
    description: str = Field(default="", max_length=100_000)
    evidence: str = Field(default="", max_length=100_000)
    suggestion: str = Field(default="", max_length=100_000)
    rule_id: str = Field(default="GEN001", max_length=50)
    severity: str = Field(default="MEDIUM")
    confidence: str = Field(default="Possible")
    agent_name: str = Field(default="unknown", max_length=100)
    line_start: int = Field(default=0, ge=0, le=1_000_000)
    line_end: int = Field(default=0, ge=0, le=1_000_000)
    fingerprint: str = Field(default="", max_length=64)
    code_snippet: str = Field(default="", max_length=100_000)


# ---------------------------------------------------------------------------
# Filter / Statistics DTOs
# ---------------------------------------------------------------------------


class FindingsFilter(BaseModel):
    """Criteria for filtering findings queries."""

    severity: Severity | None = None
    state: FindingState | None = None
    since_date: datetime | None = None
    agent_name: str | None = None
    file_path: str | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class FindingsStatistics(BaseModel):
    """Aggregated statistics about a project's findings."""

    total_count: int = 0
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_state: dict[str, int] = Field(default_factory=dict)
    by_agent: dict[str, int] = Field(default_factory=dict)
    fixed_count: int = 0
    closed_count: int = 0


class FindingSummary(BaseModel):
    """Lightweight finding representation for listing."""

    id: str
    rule_id: str
    severity: str
    confidence: str
    title: str
    file_path: str
    line_start: int
    line_end: int
    agent_name: str
    current_state: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Abstract Interfaces
# ---------------------------------------------------------------------------


class MemoryStore(ABC):
    """Abstract interface for agent memory persistence."""

    @abstractmethod
    async def save(self, **kwargs) -> str:
        """Save a memory entry. Returns the record ID."""

    @abstractmethod
    async def get_by_key(self, **kwargs) -> list[dict] | dict | str | None:
        """Retrieve memory entries by key criteria."""


class FindingsStore(ABC):
    """Abstract interface for finding persistence."""

    @abstractmethod
    async def save_findings(
        self,
        project_id: str,
        session_id: str,
        findings: list[dict],
    ) -> int:
        """Save findings from an analysis run.

        Args:
            project_id: The project these findings belong to.
            session_id: The analysis session that produced them.
            findings: List of finding dicts (from LLM output).

        Returns:
            Number of new findings saved (excluding duplicates).
        """

    @abstractmethod
    async def get_project_findings(
        self,
        project_id: str,
        filters: FindingsFilter | None = None,
    ) -> list[FindingSummary]:
        """Query findings for a project with optional filters.

        Args:
            project_id: The project to query.
            filters: Optional filter criteria.

        Returns:
            List of finding summaries matching the criteria.
        """

    @abstractmethod
    async def get_finding(self, finding_id: str) -> dict | None:
        """Get full details for a single finding.

        Args:
            finding_id: The finding UUID.

        Returns:
            Full finding dict or None if not found.
        """

    @abstractmethod
    async def update_finding_state(
        self,
        finding_id: str,
        new_state: str,
        reason: str = "",
    ) -> None:
        """Transition a finding to a new state.

        Args:
            finding_id: The finding to update.
            new_state: Target state (must be a valid transition).
            reason: Optional reason for the transition.

        Raises:
            ValueError: If the transition is invalid.
        """

    @abstractmethod
    async def delete_project_findings(
        self,
        project_id: str,
        before_date: datetime | None = None,
    ) -> int:
        """Delete findings for a project, optionally before a date.

        Args:
            project_id: The project whose findings to delete.
            before_date: Only delete findings created before this date.

        Returns:
            Number of findings deleted.
        """

    @abstractmethod
    async def get_statistics(self, project_id: str) -> FindingsStatistics:
        """Get aggregated statistics for a project.

        Args:
            project_id: The project to summarize.

        Returns:
            Aggregated statistics.
        """

    @abstractmethod
    async def get_duplicates(self, finding_id: str) -> list[FindingSummary]:
        """Get findings that are duplicates of the given finding.

        Args:
            finding_id: The finding to find duplicates for.

        Returns:
            List of duplicate finding summaries.
        """
