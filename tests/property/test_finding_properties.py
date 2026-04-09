"""Property-based tests for the Finding model."""

from __future__ import annotations

from datetime import datetime

from hypothesis import given, settings
from verdis.models.finding import Finding

from .conftest import finding_strategy


@given(f=finding_strategy())
@settings(max_examples=200)
def test_fingerprint_deterministic(f: Finding) -> None:
    """Same Finding inputs always produce the same fingerprint."""
    fp1 = f.fingerprint()
    fp2 = f.fingerprint()
    assert fp1 == fp2
    assert len(fp1) == 16


@given(f=finding_strategy())
@settings(max_examples=200)
def test_to_dict_roundtrip(f: Finding) -> None:
    """A Finding can be serialized to dict and reconstructed."""
    d = f.to_dict()
    d.pop("id", None)
    if isinstance(d.get("timestamp"), str):
        d["timestamp"] = datetime.fromisoformat(d["timestamp"])

    reconstructed = Finding(**d)

    assert reconstructed.file_path == f.file_path
    assert reconstructed.line_start == f.line_start
    assert reconstructed.line_end == f.line_end
    assert reconstructed.severity == f.severity
    assert reconstructed.confidence == f.confidence
    assert reconstructed.title == f.title
    assert reconstructed.description == f.description
    assert reconstructed.rule_id == f.rule_id
    assert reconstructed.agent_name == f.agent_name


@given(f=finding_strategy())
@settings(max_examples=200)
def test_finding_severity_always_valid(f: Finding) -> None:
    """Generated findings always have a valid severity value."""
    valid_severities = {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}
    assert f.severity in valid_severities


@given(f=finding_strategy())
@settings(max_examples=200)
def test_finding_confidence_always_valid(f: Finding) -> None:
    """Generated findings always have a valid confidence value."""
    valid_confidences = {"Verified", "Likely", "Possible", "Uncertain"}
    assert f.confidence in valid_confidences


@given(f=finding_strategy())
@settings(max_examples=200)
def test_finding_confidence_score_bounded(f: Finding) -> None:
    """confidence_score is always in [0.0, 1.0]."""
    assert 0.0 <= f.confidence_score <= 1.0


@given(f=finding_strategy())
@settings(max_examples=200)
def test_finding_line_range_valid(f: Finding) -> None:
    """line_start is always <= line_end."""
    assert f.line_start <= f.line_end
