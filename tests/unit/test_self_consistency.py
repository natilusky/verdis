"""Tests for self-consistency voting with CISC."""

from __future__ import annotations

import pytest
from verdis.models.finding import Finding
from verdis.validation.self_consistency import ConsistencyResult, SelfConsistencyChecker


def _make_finding(**kwargs: object) -> Finding:
    defaults = {
        "file_path": "src/main.py",
        "line_start": 1,
        "line_end": 5,
        "severity": "MEDIUM",
        "confidence": "Likely",
        "title": "Bug in foo",
        "description": "Issue found",
    }
    defaults.update(kwargs)
    return Finding(**defaults)


def test_finding_in_all_passes_is_verified() -> None:
    checker = SelfConsistencyChecker(line_tolerance=2)
    passes = [
        [_make_finding(title="Bug in foo")],
        [_make_finding(title="Bug in foo")],
        [_make_finding(title="Bug in foo")],
    ]
    results = checker.vote(passes)
    assert len(results) == 1
    assert results[0].ratio >= 0.66


def test_finding_in_one_pass_is_low() -> None:
    checker = SelfConsistencyChecker(line_tolerance=2)
    passes = [
        [_make_finding(title="Bug in foo")],
        [_make_finding(title="Different issue", line_start=20, line_end=25)],
        [_make_finding(title="Another issue", line_start=30, line_end=35)],
    ]
    results = checker.vote(passes)
    for r in results:
        assert r.ratio < 0.5


def test_empty_passes_returns_empty() -> None:
    assert SelfConsistencyChecker().vote([]) == []


def test_single_pass_all_findings_survive() -> None:
    checker = SelfConsistencyChecker()
    findings = [
        _make_finding(title="Bug A"),
        _make_finding(title="Bug B", line_start=20, line_end=25),
    ]
    results = checker.vote([findings])
    assert len(results) == 2
    assert all(r.ratio == 1.0 for r in results)


def test_fuzzy_line_matching() -> None:
    checker = SelfConsistencyChecker(line_tolerance=3)
    passes = [
        [_make_finding(line_start=10, line_end=15)],
        [_make_finding(line_start=11, line_end=16)],
        [_make_finding(line_start=12, line_end=17)],
    ]
    results = checker.vote(passes)
    assert len(results) == 1
    assert results[0].ratio >= 0.66
