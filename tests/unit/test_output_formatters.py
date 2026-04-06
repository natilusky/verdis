"""Tests for output formatters."""

from __future__ import annotations

import json

from verdis.models.finding import Finding
from verdis.output.json_writer import write_findings_json
from verdis.output.markdown_writer import write_findings_markdown


def _sample_findings() -> list[Finding]:
    return [
        Finding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="HIGH",
            confidence="Likely",
            title="Missing error handling",
            description="No try/except around database call",
            rule_id="ERR001",
        ),
        Finding(
            file_path="test.py",
            line_start=10,
            line_end=12,
            severity="LOW",
            confidence="Possible",
            title="Magic number",
            description="Hardcoded value 42 should be a constant",
            rule_id="MAINT001",
        ),
    ]


class TestJsonWriter:
    def test_writes_valid_json(self, tmp_path):
        output = tmp_path / "findings.json"
        write_findings_json(_sample_findings(), output)
        data = json.loads(output.read_text())
        assert "findings" in data
        assert len(data["findings"]) == 2
        assert "metadata" in data
        assert data["metadata"]["total"] == 2

    def test_empty_findings(self, tmp_path):
        output = tmp_path / "empty.json"
        write_findings_json([], output)
        data = json.loads(output.read_text())
        assert data["findings"] == []
        assert data["metadata"]["total"] == 0


class TestMarkdownWriter:
    def test_writes_markdown(self, tmp_path):
        output = tmp_path / "findings.md"
        write_findings_markdown(_sample_findings(), output)
        content = output.read_text()
        assert "# Verdis Analysis Report" in content
        assert "test.py" in content
        assert "Missing error handling" in content

    def test_includes_summary_table(self, tmp_path):
        output = tmp_path / "findings.md"
        write_findings_markdown(_sample_findings(), output)
        content = output.read_text()
        assert "| Severity | Count |" in content


class TestJsonWriterConsensusFields:
    def test_json_writer_includes_consensus_fields(self, tmp_path):
        """Verify agents_found_by and consensus fields are serialized to JSON."""
        findings = [
            Finding(
                file_path="app.py",
                line_start=1,
                line_end=5,
                severity="HIGH",
                confidence="Likely",
                title="Hardcoded secret",
                description="API key found in source",
                rule_id="SEC001",
                agents_found_by=["cto", "secops"],
                consensus=True,
            ),
        ]
        output = tmp_path / "consensus.json"
        write_findings_json(findings, output)
        data = json.loads(output.read_text())

        finding_data = data["findings"][0]
        assert finding_data["agents_found_by"] == ["cto", "secops"]
        assert finding_data["consensus"] is True


class TestMarkdownWriterEmpty:
    def test_markdown_writer_handles_empty_findings(self, tmp_path):
        """Verify markdown writer produces valid output for an empty list."""
        output = tmp_path / "empty.md"
        write_findings_markdown([], output)
        content = output.read_text()
        assert "# Verdis Analysis Report" in content
        assert "Total findings: 0" in content
