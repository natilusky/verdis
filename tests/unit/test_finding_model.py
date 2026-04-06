"""Tests for the Finding model."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from verdis.models.finding import Finding


def _make_finding(**overrides) -> Finding:
    """Create a test Finding with defaults."""
    defaults = {
        "file_path": "test.py",
        "line_start": 1,
        "line_end": 5,
        "severity": "MEDIUM",
        "confidence": "Likely",
        "title": "Test finding",
        "description": "A test description",
        "rule_id": "GEN001",
    }
    defaults.update(overrides)
    return Finding(**defaults)


class TestFindingCreation:
    def test_creates_with_defaults(self):
        f = _make_finding()
        assert f.file_path == "test.py"
        assert f.severity == "MEDIUM"
        assert f.id is not None

    def test_auto_generates_id(self):
        f1 = _make_finding()
        f2 = _make_finding()
        assert f1.id != f2.id

    def test_auto_generates_timestamp(self):
        f = _make_finding()
        assert f.timestamp is not None


class TestFindingValidation:
    def test_rejects_invalid_severity(self):
        with pytest.raises(ValidationError):
            _make_finding(severity="EXTREME")

    def test_rejects_invalid_confidence(self):
        with pytest.raises(ValidationError):
            _make_finding(confidence="Maybe")

    def test_rejects_empty_title(self):
        with pytest.raises(ValidationError):
            _make_finding(title="")

    def test_rejects_empty_file_path(self):
        with pytest.raises(ValidationError):
            _make_finding(file_path="")

    def test_rejects_invalid_line_range(self):
        with pytest.raises(ValidationError):
            _make_finding(line_start=10, line_end=5)

    def test_accepts_equal_line_range(self):
        f = _make_finding(line_start=5, line_end=5)
        assert f.line_start == f.line_end

    def test_rejects_zero_line_start(self):
        with pytest.raises(ValidationError):
            _make_finding(line_start=0)

    def test_rejects_invalid_rule_id_format(self):
        with pytest.raises(ValidationError):
            _make_finding(rule_id="bad")

    def test_normalizes_rule_id_uppercase(self):
        f = _make_finding(rule_id="sec001")
        assert f.rule_id == "SEC001"

    def test_all_severities_valid(self):
        for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]:
            f = _make_finding(severity=sev)
            assert f.severity == sev

    def test_all_confidences_valid(self):
        for conf in ["Verified", "Likely", "Possible", "Uncertain"]:
            f = _make_finding(confidence=conf)
            assert f.confidence == conf


class TestFindingFingerprint:
    def test_consistent_fingerprint(self):
        f = _make_finding()
        assert f.fingerprint() == f.fingerprint()

    def test_different_findings_different_fingerprints(self):
        f1 = _make_finding(title="Finding A")
        f2 = _make_finding(title="Finding B")
        assert f1.fingerprint() != f2.fingerprint()

    def test_fingerprint_is_16_chars(self):
        f = _make_finding()
        assert len(f.fingerprint()) == 16


class TestFindingSerialization:
    def test_to_dict_returns_dict(self):
        f = _make_finding()
        d = f.to_dict()
        assert isinstance(d, dict)
        assert d["file_path"] == "test.py"
        assert d["severity"] == "MEDIUM"

    def test_to_dict_includes_all_fields(self):
        f = _make_finding()
        d = f.to_dict()
        expected_fields = {
            "id",
            "file_path",
            "line_start",
            "line_end",
            "severity",
            "confidence",
            "title",
            "description",
            "evidence",
            "suggestion",
            "rule_id",
            "agent_name",
            "timestamp",
            "metadata",
        }
        assert expected_fields.issubset(set(d.keys()))


def test_finding_consensus_fields() -> None:
    """Finding supports agents_found_by and consensus metadata."""
    finding = Finding(
        file_path="test.py",
        line_start=10,
        line_end=15,
        severity="HIGH",
        confidence="Likely",
        title="Test issue",
        description="A test finding",
        agents_found_by=["cto", "secops"],
        consensus=True,
    )
    assert finding.agents_found_by == ["cto", "secops"]
    assert finding.consensus is True


def test_finding_consensus_defaults() -> None:
    """Finding consensus fields have sensible defaults."""
    finding = Finding(
        file_path="test.py",
        line_start=1,
        line_end=1,
        severity="LOW",
        confidence="Possible",
        title="Minimal",
        description="Minimal finding",
    )
    assert finding.agents_found_by == []
    assert finding.consensus is False
