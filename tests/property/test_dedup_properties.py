"""Property-based tests for deduplication pipeline."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st
from verdis.engine.dedup import dedup_exact, dedup_moved_code, deduplicate

from .conftest import finding_strategy

findings_list = st.lists(finding_strategy(), min_size=0, max_size=30)


@given(findings=findings_list)
@settings(max_examples=200, deadline=None)
def test_dedup_idempotent(findings) -> None:
    """dedup(dedup(x)) == dedup(x) — applying dedup twice has no further effect."""
    once = deduplicate(findings)
    twice = deduplicate(once)
    assert len(once) == len(twice)
    once_fps = sorted(f.fingerprint() for f in once)
    twice_fps = sorted(f.fingerprint() for f in twice)
    assert once_fps == twice_fps


@given(findings=findings_list)
@settings(max_examples=200, deadline=None)
def test_dedup_never_adds_findings(findings) -> None:
    """Dedup can only remove findings, never add them."""
    result = deduplicate(findings)
    assert len(result) <= len(findings)


@given(findings=findings_list)
@settings(max_examples=200, deadline=None)
def test_dedup_exact_subset(findings) -> None:
    """All findings in dedup_exact output are present in the input."""
    result = dedup_exact(findings)
    input_ids = {f.id for f in findings}
    for f in result:
        assert f.id in input_ids


@given(findings=findings_list)
@settings(max_examples=200, deadline=None)
def test_dedup_moved_code_subset(findings) -> None:
    """All findings in dedup_moved_code output are present in the input."""
    result = dedup_moved_code(findings)
    input_ids = {f.id for f in findings}
    for f in result:
        assert f.id in input_ids


@given(findings=st.lists(finding_strategy(), min_size=1, max_size=10))
@settings(max_examples=200, deadline=None)
def test_dedup_preserves_valid_findings(findings) -> None:
    """Dedup output only contains valid Finding objects."""
    result = deduplicate(findings)
    for f in result:
        assert f.severity in {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}
        assert f.confidence in {"Verified", "Likely", "Possible", "Uncertain"}
        assert 0.0 <= f.confidence_score <= 1.0
        assert f.line_start <= f.line_end
