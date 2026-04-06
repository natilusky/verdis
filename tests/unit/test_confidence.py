"""Tests for multi-signal confidence scoring."""

from __future__ import annotations

from verdis.validation.confidence import ConfidenceScorer, map_score_to_label


def test_perfect_signals_high_score():
    scorer = ConfidenceScorer()
    signals = {
        "ast_grounding": 1.0,
        "evidence_grounding": 1.0,
        "heuristic_checks": 1.0,
        "line_bounds": 1.0,
    }
    assert scorer.compute(signals) >= 0.95


def test_all_failing_signals_low_score():
    scorer = ConfidenceScorer()
    signals = {"ast_grounding": 0.1, "evidence_grounding": 0.1, "heuristic_checks": 0.1}
    assert scorer.compute(signals) < 0.2


def test_mixed_signals_medium_score():
    scorer = ConfidenceScorer()
    signals = {"ast_grounding": 0.9, "evidence_grounding": 0.2, "heuristic_checks": 0.8}
    score = scorer.compute(signals)
    assert 0.3 < score < 0.8


def test_empty_signals_returns_zero():
    assert ConfidenceScorer().compute({}) == 0.0


def test_score_clamped_to_unit_range():
    score = ConfidenceScorer().compute({"test": 0.5})
    assert 0.0 <= score <= 1.0


def test_map_score_to_verified():
    assert map_score_to_label(0.85) == "Verified"


def test_map_score_to_likely():
    assert map_score_to_label(0.65) == "Likely"


def test_map_score_to_possible():
    assert map_score_to_label(0.45) == "Possible"


def test_map_score_to_uncertain():
    assert map_score_to_label(0.2) == "Uncertain"
