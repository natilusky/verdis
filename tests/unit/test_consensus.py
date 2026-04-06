"""Unit tests for consensus voting and finding merger."""

from __future__ import annotations

import pytest

from verdis.agents.consensus import ConsensusVoter, FindingMerger
from verdis.models.finding import Finding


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

    def test_consensus_same_agent_duplicate_not_consensus(self) -> None:
        """Same agent twice is grouped but NOT consensus (only 1 distinct agent)."""
        f1 = _make_finding(agent_name="cto", rule_id="SEC001")
        f2 = _make_finding(agent_name="cto", rule_id="SEC001")

        voter = ConsensusVoter()
        results = voter.vote([f1, f2])

        assert len(results) == 1
        assert results[0].consensus is False
        assert results[0].agents_found_by == ["cto", "cto"]

    def test_consensus_different_files_not_grouped(self) -> None:
        """Same rule_id and line_start but different file_path → separate groups."""
        f1 = _make_finding(file_path="a.py", agent_name="cto", rule_id="SEC001", line_start=10)
        f2 = _make_finding(file_path="b.py", agent_name="secops", rule_id="SEC001", line_start=10)

        voter = ConsensusVoter()
        results = voter.vote([f1, f2])

        assert len(results) == 2
        assert all(not f.consensus for f in results)

    def test_consensus_line_tolerance_boundary(self) -> None:
        """line_start=10 and line_start=12 with tolerance=2 → grouped (diff=2)."""
        f1 = _make_finding(agent_name="cto", line_start=10, rule_id="SEC001")
        f2 = _make_finding(agent_name="secops", line_start=12, rule_id="SEC001")

        voter = ConsensusVoter()
        results = voter.vote([f1, f2])

        assert len(results) == 1
        assert results[0].consensus is True

    def test_consensus_line_tolerance_exceeded(self) -> None:
        """line_start=10 and line_start=13 with tolerance=2 → NOT grouped (diff=3)."""
        f1 = _make_finding(agent_name="cto", line_start=10, rule_id="SEC001")
        f2 = _make_finding(agent_name="secops", line_start=13, rule_id="SEC001")

        voter = ConsensusVoter()
        results = voter.vote([f1, f2])

        assert len(results) == 2
        assert all(not f.consensus for f in results)


class TestFindingMergerEdgeCases:
    def test_merger_keeps_highest_severity(self) -> None:
        """MEDIUM from cto + CRITICAL from secops → merged severity is CRITICAL."""
        f1 = _make_finding(agent_name="cto", severity="MEDIUM", rule_id="SEC001")
        f2 = _make_finding(agent_name="secops", severity="CRITICAL", rule_id="SEC001")

        merger = FindingMerger(line_tolerance=2)
        merged = merger.merge_group([f1, f2])

        assert merged.severity == "CRITICAL"
        assert set(merged.agents_found_by) == {"cto", "secops"}

    def test_merger_concatenates_suggestions(self) -> None:
        """Two different suggestions are joined with ' | '."""
        f1 = Finding(
            file_path="app.py",
            line_start=10,
            line_end=15,
            severity="HIGH",
            confidence="Likely",
            title="Test issue",
            description="A test finding.",
            agent_name="cto",
            rule_id="SEC001",
            suggestion="Use parameterized queries",
        )
        f2 = Finding(
            file_path="app.py",
            line_start=10,
            line_end=15,
            severity="HIGH",
            confidence="Likely",
            title="Test issue",
            description="A test finding.",
            agent_name="secops",
            rule_id="SEC001",
            suggestion="Add input validation",
        )

        merger = FindingMerger(line_tolerance=2)
        merged = merger.merge_group([f1, f2])

        assert "Use parameterized queries" in merged.suggestion
        assert "Add input validation" in merged.suggestion
        assert " | " in merged.suggestion

    def test_merger_single_finding_group(self) -> None:
        """Single finding in group gets agents_found_by=[agent_name]."""
        f1 = _make_finding(agent_name="qa", rule_id="ERR001")

        merger = FindingMerger(line_tolerance=2)
        merged = merger.merge_group([f1])

        assert merged.agents_found_by == ["qa"]

    def test_consensus_all_same_severity(self) -> None:
        """All HIGH findings → merged finding has severity HIGH."""
        f1 = _make_finding(agent_name="cto", severity="HIGH", rule_id="SEC001")
        f2 = _make_finding(agent_name="secops", severity="HIGH", rule_id="SEC001")
        f3 = _make_finding(agent_name="qa", severity="HIGH", rule_id="SEC001")

        merger = FindingMerger(line_tolerance=2)
        merged = merger.merge_group([f1, f2, f3])

        assert merged.severity == "HIGH"
        assert len(merged.agents_found_by) == 3
