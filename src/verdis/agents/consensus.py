# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false
"""Consensus voting and finding deduplication across agents."""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)

_SEVERITY_ORDER = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}

_AGENT_WEIGHTS: dict[str, float] = {
    "CTO Advisor": 1.0,
    "SecOps Agent": 1.3,
    "QA Advisor": 0.8,
}


class FindingMerger:
    """Groups and merges duplicate findings across agents.

    Findings are grouped by (file_path, rule_id, line_number)
    with a configurable line tolerance for fuzzy matching.
    """

    def __init__(self, line_tolerance: int = 2) -> None:
        self.line_tolerance = line_tolerance

    def group_findings(self, findings: list[Finding]) -> list[list[Finding]]:
        """Group findings by location and rule with fuzzy line matching."""
        groups: list[list[Finding]] = []

        for finding in findings:
            placed = False
            for group in groups:
                if self._matches_group(finding, group[0]):
                    group.append(finding)
                    placed = True
                    break
            if not placed:
                groups.append([finding])

        return groups

    def _matches_group(self, finding: Finding, representative: Finding) -> bool:
        if finding.file_path != representative.file_path:
            return False
        if finding.rule_id != representative.rule_id:
            return False
        return abs(finding.line_start - representative.line_start) <= self.line_tolerance

    def merge_group(self, group: list[Finding]) -> Finding:
        """Merge a group of related findings into one.

        Keeps highest severity, records all contributing agents.
        """
        if len(group) == 1:
            f = group[0]
            return f.model_copy(
                update={"agents_found_by": [f.agent_name]},
            )

        sorted_group = sorted(
            group,
            key=lambda f: _SEVERITY_ORDER.get(f.severity, 0),
            reverse=True,
        )
        best = sorted_group[0]
        agent_names = [f.agent_name for f in group]

        suggestions = []
        seen_suggestions: set[str] = set()
        for f in group:
            if f.suggestion and f.suggestion not in seen_suggestions:
                suggestions.append(f.suggestion)
                seen_suggestions.add(f.suggestion)

        return best.model_copy(
            update={
                "agents_found_by": agent_names,
                "suggestion": " | ".join(suggestions) if len(suggestions) > 1 else best.suggestion,
            },
        )


class ConsensusVoter:
    """Applies consensus voting across multi-agent findings.

    Algorithm:
    1. Group findings by (file, rule, line)
    2. Count distinct agents per group
    3. Mark findings with 2+ distinct agents as consensus=True
    """

    def __init__(self, line_tolerance: int = 2) -> None:
        self._merger = FindingMerger(line_tolerance=line_tolerance)

    def vote(self, findings: list[Finding]) -> list[Finding]:
        """Apply consensus voting to a list of findings."""
        if not findings:
            return []

        groups = self._merger.group_findings(findings)
        results: list[Finding] = []

        total_possible_weight = sum(_AGENT_WEIGHTS.values())

        for group in groups:
            merged = self._merger.merge_group(group)
            distinct_agents = {f.agent_name for f in group}
            has_consensus = len(distinct_agents) >= 2

            weighted_sum = sum(_AGENT_WEIGHTS.get(name, 1.0) for name in distinct_agents)
            consensus_score = (
                round(weighted_sum / total_possible_weight, 3) if total_possible_weight > 0 else 0.0
            )

            signals = dict(merged.validation_signals)
            signals["consensus_score"] = consensus_score

            merged = merged.model_copy(
                update={"consensus": has_consensus, "validation_signals": signals},
            )

            results.append(merged)

        logger.info(
            "consensus_vote_complete",
            total_input=len(findings),
            groups=len(groups),
            consensus_findings=sum(1 for f in results if f.consensus),
        )

        return results
