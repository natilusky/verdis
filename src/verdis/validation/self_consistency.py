# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownArgumentType=false
"""Self-consistency voting for multi-pass LLM findings (CISC).

Implements Cross-Inference Self-Consistency (CISC): run the same
analysis multiple times and vote on which findings appear consistently
across passes. Findings that appear in more passes are more reliable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)


@dataclass
class ConsistencyResult:
    """Result of self-consistency voting for a single finding group.

    Attributes:
        finding: The canonical (first-seen) finding for this group.
        occurrences: Number of passes in which this finding appeared.
        total_passes: Total number of passes that were voted on.
    """

    finding: Finding
    occurrences: int
    total_passes: int
    _pass_indices: list[int] = field(default_factory=list[int], repr=False, compare=False)

    @property
    def ratio(self) -> float:
        """Fraction of passes that contained this finding.

        Returns:
            occurrences / total_passes, or 0.0 when total_passes is zero.
        """
        if self.total_passes == 0:
            return 0.0
        return self.occurrences / self.total_passes


class SelfConsistencyChecker:
    """Vote on findings across multiple LLM inference passes.

    Implements CISC (Cross-Inference Self-Consistency): findings that
    appear in more passes are awarded a higher consistency ratio, making
    it easy to filter out hallucinations that only appear once.

    Args:
        line_tolerance: Maximum absolute line-number difference that
            still counts as the same finding location.
    """

    def __init__(self, line_tolerance: int = 2) -> None:
        self.line_tolerance = line_tolerance

    def _matches(self, a: Finding, b: Finding) -> bool:
        """Check whether two findings refer to the same issue.

        Two findings match when they share the same file path and
        rule_id, and their line_start values are within line_tolerance.

        Args:
            a: First finding.
            b: Second finding.

        Returns:
            True if the findings are considered equivalent.
        """
        if a.file_path != b.file_path:
            return False
        if a.rule_id != b.rule_id:
            return False
        return abs(a.line_start - b.line_start) <= self.line_tolerance

    def vote(self, passes: list[list[Finding]]) -> list[ConsistencyResult]:
        """Aggregate findings across passes and compute consistency ratios.

        Algorithm:
        1. Tag each finding with its pass index.
        2. Group findings across passes using ``_matches``.
        3. Count distinct passes per group.
        4. Return a ``ConsistencyResult`` for each group.

        Args:
            passes: A list of inference passes, each containing a list
                of ``Finding`` objects produced by that pass.

        Returns:
            A list of ``ConsistencyResult`` objects, one per unique
            finding group, sorted by descending consistency ratio.
        """
        if not passes:
            return []

        total_passes = len(passes)

        # Tagged findings: (pass_index, finding)
        tagged: list[tuple[int, Finding]] = [
            (pass_idx, finding) for pass_idx, findings in enumerate(passes) for finding in findings
        ]

        # Groups: list of (canonical_finding, set_of_pass_indices)
        groups: list[tuple[Finding, set[int]]] = []

        for pass_idx, finding in tagged:
            matched = False
            for canonical, pass_set in groups:
                if self._matches(canonical, finding):
                    pass_set.add(pass_idx)
                    matched = True
                    break
            if not matched:
                groups.append((finding, {pass_idx}))

        results = [
            ConsistencyResult(
                finding=canonical,
                occurrences=len(pass_set),
                total_passes=total_passes,
            )
            for canonical, pass_set in groups
        ]

        results.sort(key=lambda r: r.ratio, reverse=True)

        logger.info(
            "self_consistency_vote",
            total_passes=total_passes,
            unique_findings=len(results),
            high_confidence=sum(1 for r in results if r.ratio >= 0.66),
        )

        return results
