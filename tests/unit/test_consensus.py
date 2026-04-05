"""Unit tests for consensus voting and finding merger."""

from __future__ import annotations

import pytest

from nexus.agents.consensus import ConsensusVoter, FindingMerger
from nexus.models.finding import Finding


def _make_finding(
    file_path: str = "app.py",
    line_start: int = 10,
    line_end: int | None = None,
    severity: str = "MEDIUM",
    title: str = "Test issue",
    agent_name: str = "cto",
    rule_id: str = "GEN001",
    confidence: str = "Likely",
) -> Finding:
    effective_line_end = line_end if line_end is not None else line_start + 5
    return Finding(
        file_path=file_path,
        line_start=line_start,
        line_end=effective_line_end,
        severity=severity,
        confidence=confidence,
        title=title,
        description="A test finding.",
        agent_name=agent_name,
        rule_id=rule_id,
    )


class TestFindingMerger:
    def test_group_identical_findings(self) -> None:
        """Two findings at the same location and rule are grouped together."""
        f1 = _make_finding(agent_name="cto", line_start=10, rule_id="SEC001")
        f2 = _make_finding(agent_name="secops", line_start=10, rule_id="SEC001")
        f3 = _make_finding(agent_name="qa", line_start=50, rule_id="ERR001")

        merger = FindingMerger(line_tolerance=2)
        groups = merger.group_findings([f1, f2, f3])

        assert len(groups) == 2
        sizes = sorted(len(g) for g in groups)
        assert sizes == [1, 2]

    def test_fuzzy_line_match(self) -> None:
        """Findings within line_tolerance are grouped together."""
        f1 = _make_finding(agent_name="cto", line_start=10, rule_id="SEC001")
        f2 = _make_finding(agent_name="secops", line_start=11, rule_id="SEC001")

        merger = FindingMerger(line_tolerance=2)
        groups = merger.group_findings([f1, f2])
        assert len(groups) == 1
        assert len(groups[0]) == 2

    def test_different_rules_not_grouped(self) -> None:
        """Findings at the same line but different rules are separate groups."""
        f1 = _make_finding(line_start=10, rule_id="SEC001")
        f2 = _make_finding(line_start=10, rule_id="PERF001")

        merger = FindingMerger(line_tolerance=2)
        groups = merger.group_findings([f1, f2])
        assert len(groups) == 2

    def test_merge_group(self) -> None:
        """Merging a group produces one finding with all agent names."""
        f1 = _make_finding(agent_name="cto", severity="MEDIUM", confidence="Likely")
        f2 = _make_finding(agent_name="secops", severity="HIGH", confidence="Verified")

        merger = FindingMerger(line_tolerance=2)
        merged = merger.merge_group([f1, f2])

        assert merged.agents_found_by == ["cto", "secops"]
        assert merged.severity == "HIGH"


class TestConsensusVoter:
    def test_two_agent_agreement_boosts_confidence(self) -> None:
        """Finding agreed on by 2+ agents gets consensus=True."""
        f1 = _make_finding(agent_name="cto", rule_id="SEC001")
        f2 = _make_finding(agent_name="secops", rule_id="SEC001")
        f3 = _make_finding(agent_name="qa", line_start=50, rule_id="ERR001")

        voter = ConsensusVoter()
        results = voter.vote([f1, f2, f3])

        consensus_findings = [f for f in results if f.consensus]
        non_consensus = [f for f in results if not f.consensus]

        assert len(consensus_findings) == 1
        assert len(non_consensus) == 1
        assert set(consensus_findings[0].agents_found_by) == {"cto", "secops"}

    def test_single_agent_finding_kept(self) -> None:
        """Finding from only one agent is kept with consensus=False."""
        f1 = _make_finding(agent_name="cto", line_start=10, rule_id="SEC001")
        f2 = _make_finding(agent_name="qa", line_start=50, rule_id="ERR001")

        voter = ConsensusVoter()
        results = voter.vote([f1, f2])

        assert len(results) == 2
        assert all(not f.consensus for f in results)

    def test_empty_input(self) -> None:
        """Voting on empty list returns empty list."""
        voter = ConsensusVoter()
        assert voter.vote([]) == []

    def test_three_agent_agreement(self) -> None:
        """Finding agreed on by all 3 agents has consensus=True."""
        f1 = _make_finding(agent_name="cto", rule_id="SEC001")
        f2 = _make_finding(agent_name="secops", rule_id="SEC001")
        f3 = _make_finding(agent_name="qa", rule_id="SEC001")

        voter = ConsensusVoter()
        results = voter.vote([f1, f2, f3])

        assert len(results) == 1
        assert results[0].consensus is True
        assert len(results[0].agents_found_by) == 3
