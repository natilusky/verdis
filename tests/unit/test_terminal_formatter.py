"""Tests for Rich terminal output formatters."""

from __future__ import annotations

from io import StringIO

from rich.console import Console

from verdis.models.finding import Finding
from verdis.models.profile import ProjectProfile
from verdis.output.terminal import (
    CONFIDENCE_BADGES,
    SEVERITY_COLORS,
    SEVERITY_ORDER,
    format_findings,
    format_project_profile,
)


def _make_finding(**overrides) -> Finding:
    """Create a Finding with sensible defaults."""
    defaults = {
        "file_path": "test.py",
        "line_start": 1,
        "line_end": 5,
        "severity": "HIGH",
        "confidence": "Verified",
        "title": "Test issue",
        "description": "A test description",
        "rule_id": "SEC001",
    }
    defaults.update(overrides)
    return Finding(**defaults)


def _capture_output(func, *args, **kwargs) -> str:
    """Capture Rich console output as plain text."""
    buf = StringIO()
    c = Console(file=buf, force_terminal=True, width=120)
    func(*args, console=c, **kwargs)
    return buf.getvalue()


class TestFormatFindings:
    def test_empty_findings(self):
        output = _capture_output(format_findings, [])
        assert "No findings" in output

    def test_single_finding(self):
        findings = [_make_finding(title="SQL injection", severity="CRITICAL")]
        output = _capture_output(format_findings, findings)
        assert "SQL injection" in output
        assert "CRITICAL" in output
        assert "1 findings" in output

    def test_multiple_severities(self):
        findings = [
            _make_finding(severity="CRITICAL", title="Critical issue"),
            _make_finding(severity="LOW", title="Low issue", line_start=10, line_end=10),
        ]
        output = _capture_output(format_findings, findings)
        assert "CRITICAL: 1" in output
        assert "LOW: 1" in output

    def test_grouped_by_file(self):
        findings = [
            _make_finding(file_path="a.py", title="Issue A"),
            _make_finding(file_path="b.py", title="Issue B"),
        ]
        output = _capture_output(format_findings, findings)
        assert "a.py" in output
        assert "b.py" in output

    def test_shows_suggestion(self):
        findings = [_make_finding(suggestion="Use parameterized queries")]
        output = _capture_output(format_findings, findings)
        assert "parameterized queries" in output

    def test_creates_console_if_none(self):
        # Should not raise even without passing console
        format_findings([], console=None)


class TestFormatProjectProfile:
    def test_displays_profile(self):
        profile = ProjectProfile(
            name="test-project",
            path="/home/user/projects/test",
            languages={"Python": 10, "JavaScript": 5},
            file_count=15,
            total_lines=1200,
            dependencies=["flask", "sqlalchemy"],
            frameworks=["Flask", "SQLAlchemy"],
        )
        output = _capture_output(format_project_profile, profile)
        assert "test-project" in output
        assert "15" in output
        assert "1,200" in output
        assert "Python" in output
        assert "2 packages" in output
        assert "Flask" in output

    def test_no_languages(self):
        profile = ProjectProfile(name="empty", path="/home/user/projects/empty")
        output = _capture_output(format_project_profile, profile)
        assert "None detected" in output

    def test_creates_console_if_none(self):
        profile = ProjectProfile(name="t", path="/home/user/projects/t")
        format_project_profile(profile, console=None)


class TestSeverityMappings:
    """Verify severity mappings cover all Finding model values."""

    def test_all_severities_have_colors(self):
        severities = {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}
        assert set(SEVERITY_COLORS.keys()) == severities

    def test_all_confidences_have_badges(self):
        confidences = {"Verified", "Likely", "Possible", "Uncertain"}
        assert set(CONFIDENCE_BADGES.keys()) == confidences

    def test_severity_order_matches_colors(self):
        assert set(SEVERITY_ORDER) == set(SEVERITY_COLORS.keys())
