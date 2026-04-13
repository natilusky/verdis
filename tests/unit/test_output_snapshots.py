"""Snapshot tests for output formatters (JSON, Markdown, SARIF).

Uses syrupy for snapshot testing — run `pytest --snapshot-update` to
regenerate snapshots after intentional format changes.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from verdis.models.finding import Finding
from verdis.output.json_writer import write_findings_json
from verdis.output.markdown_writer import write_findings_markdown
from verdis.output.sarif import write_findings_sarif


@pytest.fixture()
def sample_findings() -> list[Finding]:
    """Create deterministic sample findings for snapshot testing."""
    return [
        Finding(
            id="test-id-001",
            file_path="src/app.py",
            line_start=10,
            line_end=15,
            severity="CRITICAL",
            confidence="Verified",
            title="SQL injection vulnerability",
            description="User input directly interpolated into SQL query",
            evidence="cursor.execute(f'SELECT * FROM users WHERE id = {user_id}')",
            suggestion="Use parameterized queries",
            rule_id="SEC001",
            agent_name="secops",
            timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        ),
        Finding(
            id="test-id-002",
            file_path="src/app.py",
            line_start=25,
            line_end=28,
            severity="MEDIUM",
            confidence="Likely",
            title="Bare except clause",
            description="Catches all exceptions including SystemExit",
            evidence="except:",
            suggestion="Use except Exception as e:",
            rule_id="QUA001",
            agent_name="qa",
            timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        ),
    ]


class TestJsonSnapshot:
    def test_json_output_structure(self, sample_findings, tmp_path, snapshot) -> None:
        """JSON output structure matches snapshot."""
        path = tmp_path / "findings.json"
        write_findings_json(sample_findings, path)
        data = json.loads(path.read_text())
        # Remove generated_at for deterministic comparison
        data.pop("generated_at", None)
        assert data == snapshot

    def test_json_metadata_counts(self, sample_findings, tmp_path) -> None:
        """JSON metadata includes correct severity counts."""
        path = tmp_path / "findings.json"
        write_findings_json(sample_findings, path)
        data = json.loads(path.read_text())
        assert data["metadata"]["total"] == 2
        assert data["metadata"]["by_severity"]["CRITICAL"] == 1
        assert data["metadata"]["by_severity"]["MEDIUM"] == 1


class TestMarkdownSnapshot:
    def test_markdown_output_structure(self, sample_findings, tmp_path, snapshot) -> None:
        """Markdown output matches snapshot."""
        path = tmp_path / "report.md"
        write_findings_markdown(sample_findings, path)
        content = path.read_text()
        # Remove date line for deterministic comparison
        lines = content.split("\n")
        filtered = [line for line in lines if not line.startswith("Generated:")]
        assert "\n".join(filtered) == snapshot

    def test_markdown_has_summary_table(self, sample_findings, tmp_path) -> None:
        """Markdown output includes summary severity table."""
        path = tmp_path / "report.md"
        write_findings_markdown(sample_findings, path)
        content = path.read_text()
        assert "| Severity | Count |" in content
        assert "| CRITICAL | 1 |" in content


class TestSarifSnapshot:
    def test_sarif_output_structure(self, sample_findings, tmp_path, snapshot) -> None:
        """SARIF output structure matches snapshot."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 1, 0, 5, tzinfo=UTC)
        path = tmp_path / "findings.sarif"
        write_findings_sarif(sample_findings, path, start_time=start, end_time=end)
        data = json.loads(path.read_text())
        # Normalize file URIs for cross-platform snapshot
        run = data["runs"][0]
        for result in run["results"]:
            for loc in result.get("locations", []):
                phys = loc.get("physicalLocation", {})
                art_loc = phys.get("artifactLocation", {})
                uri = art_loc.get("uri", "")
                if uri.startswith("file://"):
                    art_loc["uri"] = "file:///normalized/src/app.py"
        for artifact in run.get("artifacts", []):
            artifact["location"]["uri"] = "file:///normalized/src/app.py"
        # Normalize dynamic version from hatch-vcs
        tool = run.get("tool", {}).get("driver", {})
        if "version" in tool:
            tool["version"] = "0.0.0"
        assert data == snapshot

    def test_sarif_has_version(self, sample_findings, tmp_path) -> None:
        """SARIF output has correct version 2.1.0."""
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 1, 1, 0, 5, tzinfo=UTC)
        path = tmp_path / "findings.sarif"
        write_findings_sarif(sample_findings, path, start_time=start, end_time=end)
        data = json.loads(path.read_text())
        assert data["version"] == "2.1.0"
