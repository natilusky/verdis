# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false
"""AgentRunner abstract base class and AgentContext."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from verdis.models.finding import Finding


@dataclass
class AgentContext:
    """Context passed to each agent for analysis.

    Contains the code to analyze, file metadata, and optional
    search results for additional context.
    """

    file_path: str
    code: str
    language: str
    project_path: str
    session_id: str
    search_results: list[object] = field(default_factory=lambda: [])
    project_context: str = ""


class AgentRunner(ABC):
    """Abstract base class for analysis agents.

    Each agent implements `run()` to analyze code and produce
    a list of Finding objects from its specialized perspective.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier for this agent (e.g., 'cto', 'secops')."""

    @property
    @abstractmethod
    def role(self) -> str:
        """Human-readable role description."""

    @abstractmethod
    async def run(self, context: AgentContext) -> list[Finding]:
        """Analyze code and produce findings.

        Args:
            context: Analysis context with code, file info, and search results.

        Returns:
            List of Finding objects discovered by this agent.
        """
