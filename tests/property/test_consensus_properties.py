"""Property-based tests for consensus voting and finding merger."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from verdis.agents.consensus import _SEVERITY_ORDER, ConsensusVoter, FindingMerger
from verdis.models.finding import Finding

severities = st.sampled_from(["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"])
confidences = st.sampled_from(["Verified", "Likely", "Possible", "Uncertain"])
agent_names = st.sampled_from(["cto", "secops", "qa"])
rule_ids = st.from_regex(r"[A-Z]{2,5}\d{3}", fullmatch=True)


@st.composite
def finding_strategy(draw: st.DrawFn) -> Finding:
    """Generate a valid Finding with constrained fields."""
    line_start = draw(st.integers(min_value=1, max_value=1000))
    return Finding(
        file_path=draw(st.sampled_from(["app.py", "util.py", "main.py"])),
        line_start=line_start,
        line_end=draw(st.integers(min_value=line_start, max_value=line_start + 50)),
        severity=draw(severities),
        confidence=draw(confidences),
        title=draw(
            st.text(
                min_size=1,
                max_size=50,
                alphabet=st.characters(whitelist_categories=("L", "N", "Z")),
            )
        ),
        description="Test finding",
        agent_name=draw(agent_names),
        rule_id=draw(rule_ids),
    )


findings_list = st.lists(finding_strategy(), min_size=1, max_size=20)


@given(findings=findings_list)
@settings(max_examples=100)
def test_consensus_idempotent(findings: list[Finding]) -> None:
    """Applying vote twice produces the same result as applying it once.

    vote(vote(findings)) should equal vote(findings) in terms of
    count and rule_ids present.
    """
    voter = ConsensusVoter()
    once = voter.vote(findings)
    twice = voter.vote(once)

    assert len(once) == len(twice)
    once_rule_ids = sorted(f.rule_id for f in once)
    twice_rule_ids = sorted(f.rule_id for f in twice)
    assert once_rule_ids == twice_rule_ids


@given(findings=findings_list)
@settings(max_examples=100)
def test_consensus_preserves_all_findings(findings: list[Finding]) -> None:
    """Merging can only reduce the number of findings, never increase."""
    voter = ConsensusVoter()
    result = voter.vote(findings)
    assert len(result) <= len(findings)


@given(findings=st.lists(finding_strategy(), min_size=2, max_size=10))
@settings(max_examples=100)
def test_merger_severity_ordering(findings: list[Finding]) -> None:
    """Merged finding always has severity >= all group members."""
    merger = FindingMerger(line_tolerance=2)
    groups = merger.group_findings(findings)

    for group in groups:
        merged = merger.merge_group(group)
        merged_rank = _SEVERITY_ORDER[merged.severity]
        for member in group:
            assert merged_rank >= _SEVERITY_ORDER[member.severity]


@given(
    a=finding_strategy(),
    b=finding_strategy(),
)
@settings(max_examples=200)
def test_fuzzy_matching_symmetric(a: Finding, b: Finding) -> None:
    """If _matches_group(a, b) then _matches_group(b, a).

    The fuzzy line matching should be symmetric since it uses
    absolute difference.
    """
    merger = FindingMerger(line_tolerance=2)
    ab = merger._matches_group(a, b)
    ba = merger._matches_group(b, a)
    assert ab == ba


@given(findings=findings_list)
@settings(max_examples=100)
def test_consensus_output_count_bounded(findings: list[Finding]) -> None:
    """Number of output findings is bounded by the input count."""
    voter = ConsensusVoter()
    result = voter.vote(findings)
    assert len(result) <= len(findings)
