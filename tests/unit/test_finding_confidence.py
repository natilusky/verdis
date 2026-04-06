"""Tests for Finding model confidence_score and validation_signals fields."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from verdis.models.finding import Finding


def _base_finding(**kwargs: object) -> Finding:
    """Create a minimal valid Finding for testing."""
    defaults = {
        "file_path": "src/main.py",
        "line_start": 1,
        "line_end": 10,
        "severity": "MEDIUM",
        "confidence": "Likely",
        "title": "Test finding",
        "description": "A test finding description.",
    }
    defaults.update(kwargs)  # type: ignore[arg-type]
    return Finding(**defaults)  # type: ignore[arg-type]


def test_finding_default_confidence_score() -> None:
    """confidence_score field defaults to 0.0."""
    finding = _base_finding()
    assert finding.confidence_score == 0.0


def test_finding_custom_confidence_score() -> None:
    """confidence_score accepts float values in 0.0-1.0 range."""
    finding = _base_finding(confidence_score=0.85)
    assert finding.confidence_score == 0.85

    # boundary values
    finding_min = _base_finding(confidence_score=0.0)
    assert finding_min.confidence_score == 0.0

    finding_max = _base_finding(confidence_score=1.0)
    assert finding_max.confidence_score == 1.0


def test_finding_validation_signals_default() -> None:
    """validation_signals defaults to an empty dict."""
    finding = _base_finding()
    assert finding.validation_signals == {}


def test_finding_validation_signals_populated() -> None:
    """validation_signals stores per-layer signal scores."""
    signals = {
        "ast_grounding": 0.9,
        "evidence_grounding": 0.75,
        "cross_agent": 0.6,
    }
    finding = _base_finding(validation_signals=signals)
    assert finding.validation_signals == signals


def test_finding_confidence_score_bounds() -> None:
    """confidence_score rejects values greater than 1.0."""
    with pytest.raises(ValidationError):
        _base_finding(confidence_score=1.1)

    with pytest.raises(ValidationError):
        _base_finding(confidence_score=-0.1)
