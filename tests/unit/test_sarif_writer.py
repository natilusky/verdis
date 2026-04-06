"""Tests for the SARIF writer module."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from verdis.models.finding import Finding
from verdis.output.sarif import (
    _build_artifacts,
    _build_result,
    _build_rules,
    _infer_language,
    _severity_to_sarif_level,
    write_findings_sarif,
)


@pytest.fixture
def sample_findings() -> list[Finding]:
    """Create sample findings for testing."""
    return [
        Finding(
            file_path="src/main.py",
            line_start=10,
            line_end=15,
            severity="CRITICAL",
            confidence="Verified",
            title="SQL injection vulnerability",
            description="Unsafe query construction",
            evidence='query = f"SELECT * FROM users WHERE id = {user_id}"',
            suggestion="Use parameterized queries",
            rule_id="SEC001",
            agent_name="Security Agent",
        ),
        Finding(
            file_path="src/main.py",
            line_start=20,
            line_end=22,
            severity="HIGH",
            confidence="Likely",
            title="Bare except clause",
            description="Exception handler too broad",
            evidence="except:",
            rule_id="ERR001",
            agent_name="Error Handler Agent",
        ),
        Finding(
            file_path="src/utils.py",
            line_start=5,
            line_end=8,
            severity="MEDIUM",
            confidence="Possible",
            title="N+1 query pattern",
            description="Performance issue with queries in loop",
            evidence="for item in items:\n    cursor.execute(...)",
            rule_id="PERF001",
            agent_name="Performance Agent",
        ),
    ]


class TestSeverityMapping:
    """Test severity to SARIF level mapping."""

    def test_critical_maps_to_error(self):
        """CRITICAL severity maps to error level."""
        assert _severity_to_sarif_level("CRITICAL") == "error"

    def test_high_maps_to_error(self):
        """HIGH severity maps to error level."""
        assert _severity_to_sarif_level("HIGH") == "error"

    def test_medium_maps_to_warning(self):
        """MEDIUM severity maps to warning level."""
        assert _severity_to_sarif_level("MEDIUM") == "warning"

    def test_low_maps_to_note(self):
        """LOW severity maps to note level."""
        assert _severity_to_sarif_level("LOW") == "note"

    def test_info_maps_to_note(self):
        """INFO severity maps to note level."""
        assert _severity_to_sarif_level("INFO") == "note"

    def test_unknown_severity_defaults_to_note(self):
        """Unknown severity defaults to note."""
        assert _severity_to_sarif_level("UNKNOWN") == "note"


class TestRuleBuilding:
    """Test rule building from findings."""

    def test_build_rules_deduplicates_by_rule_id(self, sample_findings):
        """Duplicate rule_ids produce only one rule."""
        # Add another finding with SEC001
        dup_finding = sample_findings[0]
        findings = sample_findings + [dup_finding]
        rules = _build_rules(findings)
        rule_ids = [r["id"] for r in rules]
        assert rule_ids.count("SEC001") == 1

    def test_build_rules_includes_description(self, sample_findings):
        """Rules include title and description."""
        rules = _build_rules(sample_findings)
        assert len(rules) >= 1
        rule = rules[0]
        assert "shortDescription" in rule
        assert "fullDescription" in rule

    def test_build_rules_has_default_configuration(self, sample_findings):
        """Rules have default configuration with level."""
        rules = _build_rules(sample_findings)
        assert len(rules) >= 1
        rule = rules[0]
        assert "defaultConfiguration" in rule
        assert "level" in rule["defaultConfiguration"]

    def test_build_rules_empty_findings(self):
        """Empty findings produce empty rules."""
        rules = _build_rules([])
        assert rules == []

    def test_build_rules_multiple_severities(self, sample_findings):
        """Rules reflect correct severity levels."""
        rules = _build_rules(sample_findings)
        rule_map = {r["id"]: r for r in rules}
        # Check SEC001 (CRITICAL) maps to error
        assert rule_map["SEC001"]["defaultConfiguration"]["level"] == "error"
        # Check PERF001 (MEDIUM) maps to warning
        assert rule_map["PERF001"]["defaultConfiguration"]["level"] == "warning"


class TestArtifactBuilding:
    """Test artifact building from findings."""

    def test_build_artifacts_deduplicates_files(self, sample_findings):
        """Same file produces only one artifact."""
        artifacts = _build_artifacts(sample_findings)
        uris = [a["location"]["uri"] for a in artifacts]
        # Count URIs containing main.py (now file:// URIs)
        main_py_uris = [u for u in uris if "main.py" in u]
        assert len(main_py_uris) == 1

    def test_build_artifacts_includes_language(self, sample_findings):
        """Artifacts include inferred language."""
        artifacts = _build_artifacts(sample_findings)
        py_artifact = next(a for a in artifacts if "main.py" in a["location"]["uri"])
        assert py_artifact["sourceLanguage"] == "python"

    def test_build_artifacts_empty_findings(self):
        """Empty findings produce empty artifacts."""
        artifacts = _build_artifacts([])
        assert artifacts == []

    def test_build_artifacts_multiple_files(self, sample_findings):
        """Multiple files produce multiple artifacts."""
        artifacts = _build_artifacts(sample_findings)
        assert len(artifacts) == 2
        uris = [a["location"]["uri"] for a in artifacts]
        # Check that URIs contain the expected file names (now file:// URIs)
        assert any("main.py" in u for u in uris)
        assert any("utils.py" in u for u in uris)


class TestLanguageInference:
    """Test language inference from file paths."""

    def test_infer_python(self):
        """Python files inferred correctly."""
        assert _infer_language("main.py") == "python"
        assert _infer_language("src/utils.py") == "python"

    def test_infer_javascript(self):
        """JavaScript files inferred correctly."""
        assert _infer_language("main.js") == "javascript"
        assert _infer_language("app.jsx") == "javascript"

    def test_infer_typescript(self):
        """TypeScript files inferred correctly."""
        assert _infer_language("main.ts") == "typescript"
        assert _infer_language("App.tsx") == "typescript"

    def test_infer_go(self):
        """Go files inferred correctly."""
        assert _infer_language("main.go") == "go"

    def test_infer_rust(self):
        """Rust files inferred correctly."""
        assert _infer_language("main.rs") == "rust"

    def test_infer_java(self):
        """Java files inferred correctly."""
        assert _infer_language("Main.java") == "java"

    def test_infer_csharp(self):
        """C# files inferred correctly."""
        assert _infer_language("Program.cs") == "csharp"

    def test_infer_cpp(self):
        """C++ files inferred correctly."""
        assert _infer_language("main.cpp") == "cpp"
        assert _infer_language("main.cc") == "cpp"

    def test_infer_unknown_extension(self):
        """Unknown extensions default to unknown."""
        assert _infer_language("script.xyz") == "unknown"


class TestResultBuilding:
    """Test SARIF result building."""

    def test_build_result_has_required_fields(self, sample_findings):
        """Results include required SARIF fields."""
        rules = _build_rules(sample_findings)
        artifacts = _build_artifacts(sample_findings)
        rule_index = {r["id"]: i for i, r in enumerate(rules)}
        artifact_index = {a["location"]["uri"]: i for i, a in enumerate(artifacts)}

        result = _build_result(sample_findings[0], rule_index, artifact_index)

        assert "ruleId" in result
        assert "level" in result
        assert "message" in result
        assert "locations" in result
        assert "fingerprints" in result
        assert "properties" in result

    def test_build_result_message_includes_title(self, sample_findings):
        """Result message includes finding title."""
        rules = _build_rules(sample_findings)
        artifacts = _build_artifacts(sample_findings)
        rule_index = {r["id"]: i for i, r in enumerate(rules)}
        artifact_index = {a["location"]["uri"]: i for i, a in enumerate(artifacts)}

        result = _build_result(sample_findings[0], rule_index, artifact_index)
        assert sample_findings[0].title in result["message"]["text"]

    def test_build_result_properties_include_confidence(self, sample_findings):
        """Result properties include confidence."""
        rules = _build_rules(sample_findings)
        artifacts = _build_artifacts(sample_findings)
        rule_index = {r["id"]: i for i, r in enumerate(rules)}
        artifact_index = {a["location"]["uri"]: i for i, a in enumerate(artifacts)}

        result = _build_result(sample_findings[0], rule_index, artifact_index)
        assert result["properties"]["confidence"] == sample_findings[0].confidence

    def test_build_result_properties_include_agent(self, sample_findings):
        """Result properties include agent name."""
        rules = _build_rules(sample_findings)
        artifacts = _build_artifacts(sample_findings)
        rule_index = {r["id"]: i for i, r in enumerate(rules)}
        artifact_index = {a["location"]["uri"]: i for i, a in enumerate(artifacts)}

        result = _build_result(sample_findings[0], rule_index, artifact_index)
        assert result["properties"]["agent_name"] == sample_findings[0].agent_name

    def test_build_result_includes_artifact_index(self, sample_findings):
        """Result includes artifact index reference."""
        rules = _build_rules(sample_findings)
        artifacts = _build_artifacts(sample_findings)
        rule_index = {r["id"]: i for i, r in enumerate(rules)}
        artifact_index = {a["location"]["uri"]: i for i, a in enumerate(artifacts)}

        result = _build_result(sample_findings[0], rule_index, artifact_index)
        assert "index" in result["locations"][0]["physicalLocation"]["artifactLocation"]


class TestSARIFDocumentStructure:
    """Test complete SARIF document structure."""

    def test_write_sarif_basic_structure(self, sample_findings, tmp_path):
        """SARIF document has correct top-level structure."""
        output_path = tmp_path / "results.sarif"
        write_findings_sarif(sample_findings, output_path)

        sarif = json.loads(output_path.read_text())
        assert sarif["$schema"].endswith("sarif-schema-2.1.0.json")
        assert sarif["version"] == "2.1.0"
        assert "runs" in sarif
        assert len(sarif["runs"]) == 1

    def test_write_sarif_includes_tool_info(self, sample_findings, tmp_path):
        """SARIF includes tool driver information."""
        output_path = tmp_path / "results.sarif"
        write_findings_sarif(sample_findings, output_path)

        sarif = json.loads(output_path.read_text())
        run = sarif["runs"][0]
        assert "tool" in run
        assert "driver" in run["tool"]
        driver = run["tool"]["driver"]
        assert "name" in driver
        assert "version" in driver
        assert "rules" in driver

    def test_write_sarif_includes_invocation(self, sample_findings, tmp_path):
        """SARIF includes invocation information."""
        output_path = tmp_path / "results.sarif"
        write_findings_sarif(sample_findings, output_path)

        sarif = json.loads(output_path.read_text())
        run = sarif["runs"][0]
        assert "invocations" in run
        assert len(run["invocations"]) > 0
        invocation = run["invocations"][0]
        assert "startTimeUtc" in invocation
        assert "endTimeUtc" in invocation

    def test_write_sarif_with_custom_timestamps(self, sample_findings, tmp_path):
        """SARIF respects custom start/end times."""
        output_path = tmp_path / "results.sarif"
        start = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        end = datetime(2024, 1, 1, 12, 1, 0, tzinfo=timezone.utc)

        write_findings_sarif(sample_findings, output_path, start_time=start, end_time=end)

        sarif = json.loads(output_path.read_text())
        invocation = sarif["runs"][0]["invocations"][0]
        assert start.isoformat() in invocation["startTimeUtc"]
        assert end.isoformat() in invocation["endTimeUtc"]

    def test_write_sarif_includes_results(self, sample_findings, tmp_path):
        """SARIF includes findings as results."""
        output_path = tmp_path / "results.sarif"
        write_findings_sarif(sample_findings, output_path)

        sarif = json.loads(output_path.read_text())
        run = sarif["runs"][0]
        assert "results" in run
        assert len(run["results"]) == len(sample_findings)

    def test_write_sarif_empty_findings(self, tmp_path):
        """SARIF handles empty findings list."""
        output_path = tmp_path / "results.sarif"
        write_findings_sarif([], output_path)

        sarif = json.loads(output_path.read_text())
        run = sarif["runs"][0]
        assert run["results"] == []
        assert run["artifacts"] == []

    def test_write_sarif_returns_path(self, sample_findings, tmp_path):
        """write_findings_sarif returns output path."""
        output_path = tmp_path / "results.sarif"
        result = write_findings_sarif(sample_findings, output_path)
        assert result == output_path
        assert result.exists()

    def test_write_sarif_file_is_valid_json(self, sample_findings, tmp_path):
        """Written SARIF file is valid JSON."""
        output_path = tmp_path / "results.sarif"
        write_findings_sarif(sample_findings, output_path)

        # Should be parseable without errors
        data = json.loads(output_path.read_text())
        assert isinstance(data, dict)

    def test_write_sarif_invalid_start_time_raises_error(self, sample_findings, tmp_path):
        """Timezone-naive start_time raises ValueError."""
        output_path = tmp_path / "results.sarif"
        naive_time = datetime(2024, 1, 1, 12, 0, 0)  # No tzinfo

        with pytest.raises(ValueError, match="timezone-aware"):
            write_findings_sarif(
                sample_findings,
                output_path,
                start_time=naive_time,
            )

    def test_write_sarif_invalid_end_time_raises_error(self, sample_findings, tmp_path):
        """Timezone-naive end_time raises ValueError."""
        output_path = tmp_path / "results.sarif"
        utc_time = datetime.now(tz=timezone.utc)
        naive_time = datetime(2024, 1, 1, 12, 0, 0)  # No tzinfo

        with pytest.raises(ValueError, match="timezone-aware"):
            write_findings_sarif(
                sample_findings,
                output_path,
                start_time=utc_time,
                end_time=naive_time,
            )
