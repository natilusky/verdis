# pyright: reportArgumentType=false
"""VerdisCrew orchestrator for running multiple agents with consensus."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import structlog

from verdis.agents.consensus import ConsensusVoter

if TYPE_CHECKING:
    from verdis.agents.runner import AgentContext, AgentRunner
    from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)

VALID_AGENT_NAMES = {"cto", "secops", "qa"}


def parse_agent_names(agents_str: str) -> list[str]:
    """Parse and validate comma-separated agent names.

    Args:
        agents_str: Comma-separated agent names (e.g., "cto,secops").

    Returns:
        List of validated agent name strings.

    Raises:
        ValueError: If any agent name is not in VALID_AGENT_NAMES.
    """
    names = [n.strip().lower() for n in agents_str.split(",") if n.strip()]
    for name in names:
        if name not in VALID_AGENT_NAMES:
            msg = f"Unknown agent: '{name}'. Valid agents: {', '.join(sorted(VALID_AGENT_NAMES))}"
            raise ValueError(msg)
    return names


class VerdisCrew:
    """Orchestrates multiple analysis agents and applies consensus voting.

    Runs all agents in parallel on the same code context, collects
    their findings, and applies consensus voting to deduplicate
    and rank results.
    """

    def __init__(
        self,
        agents: list[AgentRunner],
        voter: ConsensusVoter | None = None,
    ) -> None:
        self.agents = agents
        self._voter = voter or ConsensusVoter()

    async def analyze(self, context: AgentContext) -> list[Finding]:
        """Run all agents in parallel and apply consensus voting.

        If any agent fails, its findings are skipped (logged at warning).

        Args:
            context: Analysis context for all agents.

        Returns:
            Deduplicated, consensus-voted findings.
        """
        all_findings: list[Finding] = []

        tasks = [self._run_agent(agent, context) for agent in self.agents]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for agent, result in zip(self.agents, results, strict=False):
            if isinstance(result, Exception):
                logger.warning(
                    "agent_failed",
                    agent=agent.name,
                    error=str(result),
                )
                continue
            all_findings.extend(result)

        logger.info(
            "crew_analysis_complete",
            agents_run=len(self.agents),
            total_raw_findings=len(all_findings),
        )

        return self._voter.vote(all_findings)

    @staticmethod
    async def _run_agent(
        agent: AgentRunner,
        context: AgentContext,
    ) -> list[Finding]:
        """Run a single agent with timeout protection."""
        return await asyncio.wait_for(agent.run(context), timeout=120.0)
