"""Tests for the FindingValidator module."""

from __future__ import annotations

import json

import pytest

from verdis.models.finding import Finding
from verdis.validation.schema import FindingValidator, get_finding_json_schema, get_outlines_schema


@pytest.fixture
def validator() -> FindingValidator:
    """Create a FindingValidator instance."""
    return FindingValidator()


@pytest.fixture
def sample_code() -> str:
    """Sample Python code for validation."""
    return """def process_data(items):
    total = 0
    for item in items:
        total += item.get("price", 0)
    return total

def unsafe_query(user_id):
    query = f"SELECT * FROM users WHERE id = {user_id}"
    return db.execute(query)
"""


class TestJSONParsing:
    """Test JSON parsing with various input formats."""

    def test_parse_valid_json_array(self, validator):
        """Parse valid JSON array."""
        json_str = '[{"title": "test", "description": "desc"}]'
        result = validator._parse_json(json_str)
        assert isinstance(result, list)
        assert len(result) == 1

    def test_parse_valid_json_object_converts_to_array(self, validator):
        """Single JSON object is wrapped in array."""
        json_str = '{"title": "test", "description": "desc"}'
        result = validator._parse_json(json_str)
        assert isinstance(result, list)
        assert len(result) == 1

    def test_parse_json_in_markdown_block(self, validator):
        """Extract JSON from markdown code block."""
        json_str = """
        Here is the analysis:
        ```json
        [{"title": "issue", "description": "problem"}]
        ```
        Some explanation after.
        """
        result = validator._parse_json(json_str)
        assert isinstance(result, list)
        assert result[0]["title"] == "issue"

    def test_parse_json_in_markdown_block_no_language(self, validator):
        """Extract JSON from markdown block without language tag."""
        json_str = """
        ```
        [{"title": "test", "description": "desc"}]
        ```
        """
        result = validator._parse_json(json_str)
        assert isinstance(result, list)

    def test_parse_invalid_json_raises_error(self, validator):
        """Invalid JSON raises JSONDecodeError."""
        json_str = "{ invalid json }"
        with pytest.raises(json.JSONDecodeError):
            validator._parse_json(json_str)

    def test_parse_empty_string_raises_error(self, validator):
        """Empty string raises JSONDecodeError."""
        with pytest.raises(json.JSONDecodeError):
            validator._parse_json("")

    def test_parse_json_with_whitespace(self, validator):
        """Handle JSON with extra whitespace."""
        json_str = """

        [
            {
                "title": "test",
                "description": "desc"
            }
        ]
        """
        result = validator._parse_json(json_str)
        assert len(result) == 1


class TestSchemaValidation:
    """Test Pydantic schema validation."""

    def test_validate_schema_valid_finding(self, validator, sample_code):
        """Valid finding passes schema validation."""
        data = {
            "file_path": "test.py",
            "line_start": 1,
            "line_end": 5,
            "severity": "MEDIUM",
            "confidence": "Likely",
            "title": "Test issue",
            "description": "A test issue description",
            "evidence": "relevant code",
            "rule_id": "GEN001",
        }
        finding = validator._validate_schema(data, "test.py")
        assert finding is not None
        assert finding.title == "Test issue"

    def test_validate_schema_missing_required_field(self, validator):
        """Missing required field fails validation."""
        data = {
            "file_path": "test.py",
            "line_start": 1,
            # Missing line_end, severity, etc.
        }
        finding = validator._validate_schema(data, "test.py")
        assert finding is None

    def test_validate_schema_invalid_severity(self, validator):
        """Invalid severity value fails validation."""
        data = {
            "file_path": "test.py",
            "line_start": 1,
            "line_end": 5,
            "severity": "EXTREME",  # Invalid
            "confidence": "Likely",
            "title": "Issue",
            "description": "Description",
            "rule_id": "GEN001",
        }
        finding = validator._validate_schema(data, "test.py")
        assert finding is None

    def test_validate_schema_invalid_confidence(self, validator):
        """Invalid confidence value fails validation."""
        data = {
            "file_path": "test.py",
            "line_start": 1,
            "line_end": 5,
            "severity": "MEDIUM",
            "confidence": "Maybe",  # Invalid
            "title": "Issue",
            "description": "Description",
            "rule_id": "GEN001",
        }
        finding = validator._validate_schema(data, "test.py")
        assert finding is None

    def test_validate_schema_all_severities(self, validator):
        """All valid severity values are accepted."""
        for severity in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]:
            data = {
                "file_path": "test.py",
                "line_start": 1,
                "line_end": 5,
                "severity": severity,
                "confidence": "Likely",
                "title": "Issue",
                "description": "Description",
                "rule_id": "GEN001",
            }
            finding = validator._validate_schema(data, "test.py")
            assert finding is not None
            assert finding.severity == severity

    def test_validate_schema_all_confidences(self, validator):
        """All valid confidence values are accepted."""
        for confidence in ["Verified", "Likely", "Possible", "Uncertain"]:
            data = {
                "file_path": "test.py",
                "line_start": 1,
                "line_end": 5,
                "severity": "MEDIUM",
                "confidence": confidence,
                "title": "Issue",
                "description": "Description",
                "rule_id": "GEN001",
            }
            finding = validator._validate_schema(data, "test.py")
            assert finding is not None
            assert finding.confidence == confidence


class TestEvidenceValidation:
    """Test evidence grounding validation."""

    def test_validate_evidence_line_bounds_valid(self, validator, sample_code):
        """Valid line bounds pass validation."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="MEDIUM",
            confidence="Likely",
            title="Test",
            description="Test issue",
        )
        result = validator._validate_evidence(finding, sample_code)
        assert result.confidence == "Likely"  # Should not downgrade

    def test_validate_evidence_line_start_exceeds_bounds(self, validator, sample_code):
        """Line start beyond source length downgrades confidence."""
        finding = Finding(
            file_path="test.py",
            line_start=100,  # Beyond sample_code
            line_end=105,
            severity="MEDIUM",
            confidence="Verified",
            title="Test",
            description="Test issue",
        )
        result = validator._validate_evidence(finding, sample_code)
        # Confidence should be downgraded
        assert result.confidence in ["Likely", "Possible", "Uncertain"]

    def test_validate_evidence_line_end_exceeds_bounds(self, validator, sample_code):
        """Line end beyond source length downgrades confidence."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=100,  # Beyond sample_code
            severity="MEDIUM",
            confidence="Verified",
            title="Test",
            description="Test issue",
        )
        result = validator._validate_evidence(finding, sample_code)
        assert result.confidence in ["Likely", "Possible", "Uncertain"]

    def test_validate_evidence_single_line(self, validator, sample_code):
        """Single line finding validates correctly."""
        finding = Finding(
            file_path="test.py",
            line_start=5,
            line_end=5,  # Same line
            severity="MEDIUM",
            confidence="Verified",
            title="Test",
            description="Test issue",
        )
        result = validator._validate_evidence(finding, sample_code)
        # Should not downgrade for valid single-line finding
        assert result.confidence == "Verified"

    def test_validate_evidence_exists_exact_match(self, validator, sample_code):
        """Evidence snippet found exactly in source."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=3,
            severity="MEDIUM",
            confidence="Likely",
            title="Test",
            description="Test issue",
            evidence="def process_data(items):",
        )
        result = validator._validate_evidence(finding, sample_code)
        # Evidence found, so no downgrade
        assert result.confidence == "Likely"

    def test_validate_evidence_not_found_downgrades(self, validator, sample_code):
        """Evidence not found in source downgrades confidence."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=3,
            severity="MEDIUM",
            confidence="Verified",
            title="Test",
            description="Test issue",
            evidence="nonexistent code pattern",
        )
        result = validator._validate_evidence(finding, sample_code)
        assert result.confidence in ["Likely", "Possible", "Uncertain"]

    def test_validate_evidence_fuzzy_whitespace_match(self, validator, sample_code):
        """Evidence matches with whitespace normalization (partial match)."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=3,
            severity="MEDIUM",
            confidence="Likely",
            title="Test",
            description="Test issue",
            evidence="process_data",  # Substring that will match
        )
        result = validator._validate_evidence(finding, sample_code)
        # Should match with fuzzy matching
        assert result.confidence == "Likely"

    def test_validate_evidence_empty_string_accepted(self, validator, sample_code):
        """Empty evidence is accepted."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="MEDIUM",
            confidence="Likely",
            title="Test",
            description="Test issue",
            evidence="",
        )
        result = validator._validate_evidence(finding, sample_code)
        assert result.confidence == "Likely"  # No downgrade for empty evidence


class TestFullValidationPipeline:
    """Test complete validation pipeline."""

    def test_validate_findings_valid_json(self, validator, sample_code):
        """Validate valid findings from JSON."""
        json_str = json.dumps(
            [
                {
                    "file_path": "test.py",
                    "line_start": 1,
                    "line_end": 5,
                    "severity": "MEDIUM",
                    "confidence": "Likely",
                    "title": "Issue 1",
                    "description": "Description 1",
                    "evidence": "def process_data",
                    "rule_id": "GEN001",
                }
            ]
        )
        findings, errors = validator.validate_findings(json_str, sample_code, "test.py")
        assert len(findings) == 1
        assert len(errors) == 0

    def test_validate_findings_invalid_json(self, validator, sample_code):
        """Invalid JSON produces error."""
        json_str = "{ bad json }"
        findings, errors = validator.validate_findings(json_str, sample_code, "test.py")
        assert len(findings) == 0
        assert len(errors) > 0

    def test_validate_findings_mixed_valid_invalid(self, validator, sample_code):
        """Mix of valid and invalid findings."""
        json_str = json.dumps(
            [
                {
                    "file_path": "test.py",
                    "line_start": 1,
                    "line_end": 5,
                    "severity": "MEDIUM",
                    "confidence": "Likely",
                    "title": "Valid issue",
                    "description": "Description",
                    "evidence": "def",
                    "rule_id": "GEN001",
                },
                {
                    "file_path": "test.py",
                    "line_start": 1,
                    # Missing required fields
                },
            ]
        )
        findings, errors = validator.validate_findings(json_str, sample_code, "test.py")
        assert len(findings) >= 1

    def test_validate_findings_empty_input(self, validator):
        """Empty input returns empty findings."""
        findings, errors = validator.validate_findings("", "", "test.py")
        assert len(findings) == 0

    def test_validate_findings_with_think_blocks(self, validator, sample_code):
        """Strip think blocks from LLM response."""
        json_str = """
        <think>
        Let me analyze this code...
        </think>
        [
            {
                "file_path": "test.py",
                "line_start": 1,
                "line_end": 5,
                "severity": "MEDIUM",
                "confidence": "Likely",
                "title": "Issue",
                "description": "Description",
                "rule_id": "GEN001"
            }
        ]
        """
        findings, errors = validator.validate_findings(json_str, sample_code, "test.py")
        # Should still find the valid JSON despite think tags
        assert len(findings) >= 1 or len(errors) == 0


class TestSchemaFunctions:
    """Test schema utility functions."""

    def test_get_finding_json_schema_returns_dict(self):
        """get_finding_json_schema returns dictionary."""
        schema = get_finding_json_schema()
        assert isinstance(schema, dict)

    def test_get_finding_json_schema_has_properties(self):
        """Schema includes expected properties."""
        schema = get_finding_json_schema()
        assert "properties" in schema or "title" in schema

    def test_get_finding_json_schema_is_serializable(self):
        """Schema can be serialized to JSON string."""
        schema = get_finding_json_schema()
        json_str = json.dumps(schema, default=str)
        assert isinstance(json_str, str)

    def test_get_outlines_schema_returns_string(self):
        """get_outlines_schema returns string."""
        schema = get_outlines_schema()
        assert isinstance(schema, str)

    def test_get_outlines_schema_is_valid_json(self):
        """Outlines schema is valid JSON."""
        schema_str = get_outlines_schema()
        schema = json.loads(schema_str)
        assert isinstance(schema, dict)

    def test_outlines_schema_is_compact(self):
        """Outlines schema uses compact JSON format (no extra whitespace)."""
        schema_str = get_outlines_schema()
        # Should be a compact string without extra formatting whitespace
        assert isinstance(schema_str, str)
        # No trailing newlines
        assert not schema_str.endswith("\n")
        # No leading/trailing spaces
        assert schema_str == schema_str.strip()


class TestConfidenceDowngrading:
    """Test confidence downgrading mechanism."""

    def test_downgrade_verified_to_likely(self, validator):
        """Downgrade Verified → Likely."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="MEDIUM",
            confidence="Verified",
            title="Test",
            description="Test",
        )
        downgraded = validator._adjust_confidence(finding, grounded=False)
        assert downgraded.confidence == "Likely"

    def test_downgrade_likely_to_possible(self, validator):
        """Downgrade Likely → Possible."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="MEDIUM",
            confidence="Likely",
            title="Test",
            description="Test",
        )
        downgraded = validator._adjust_confidence(finding, grounded=False)
        assert downgraded.confidence == "Possible"

    def test_downgrade_possible_to_uncertain(self, validator):
        """Downgrade Possible → Uncertain."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="MEDIUM",
            confidence="Possible",
            title="Test",
            description="Test",
        )
        downgraded = validator._adjust_confidence(finding, grounded=False)
        assert downgraded.confidence == "Uncertain"

    def test_uncertain_stays_uncertain(self, validator):
        """Uncertain confidence stays Uncertain (floor)."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="MEDIUM",
            confidence="Uncertain",
            title="Test",
            description="Test",
        )
        downgraded = validator._adjust_confidence(finding, grounded=False)
        assert downgraded.confidence == "Uncertain"

    def test_no_downgrade_when_grounded(self, validator):
        """Confidence unchanged when evidence is grounded."""
        finding = Finding(
            file_path="test.py",
            line_start=1,
            line_end=5,
            severity="MEDIUM",
            confidence="Verified",
            title="Test",
            description="Test",
        )
        result = validator._adjust_confidence(finding, grounded=True)
        assert result.confidence == "Verified"
