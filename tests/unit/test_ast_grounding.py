"""Unit tests for ASTGroundingValidator.

Verifies that the validator correctly detects:
- valid and invalid symbol references in finding text
- valid and out-of-bounds line ranges
- neutral behaviour for unsupported languages
- correct aggregate score computation
"""

from __future__ import annotations

import pytest

from nexus.models.finding import Finding
from nexus.validation.ast_grounding import ASTGroundingValidator, GroundingResult

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

SAMPLE_PYTHON = """\
import os
from pathlib import Path


def process_file(path: str) -> bool:
    \"\"\"Process a single file.\"\"\"
    if not os.path.exists(path):
        return False
    content = Path(path).read_text()
    return len(content) > 0


class FileProcessor:
    \"\"\"Processes multiple files.\"\"\"

    def __init__(self, root: str) -> None:
        self.root = root

    def run(self) -> list[str]:
        \"\"\"Run processing on all files.\"\"\"
        return []
"""

SAMPLE_RUST = """\
fn main() {
    println!("hello");
}
"""


def _make_finding(
    title: str = "Test finding",
    description: str = "A test description.",
    line_start: int = 5,
    line_end: int = 10,
    file_path: str = "app.py",
    severity: str = "MEDIUM",
    confidence: str = "Likely",
    rule_id: str = "GEN001",
) -> Finding:
    """Create a minimal Finding for testing."""
    return Finding(
        file_path=file_path,
        line_start=line_start,
        line_end=line_end,
        severity=severity,  # type: ignore[arg-type]
        confidence=confidence,  # type: ignore[arg-type]
        title=title,
        description=description,
        rule_id=rule_id,
    )


@pytest.fixture()
def validator() -> ASTGroundingValidator:
    """Return a fresh ASTGroundingValidator instance."""
    return ASTGroundingValidator()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestASTGroundingValidator:
    def test_valid_symbol_passes(self, validator: ASTGroundingValidator) -> None:
        """Finding referencing 'process_file' passes with symbol_exists=True."""
        finding = _make_finding(
            title="process_file does not handle empty files",
            description="The process_file function returns False for empty content.",
            line_start=5,
            line_end=10,
        )
        result = validator.validate(finding, SAMPLE_PYTHON, "python")

        assert result.symbol_exists is True
        assert result.passed

    def test_valid_line_range_passes(self, validator: ASTGroundingValidator) -> None:
        """Finding at lines 6-11 passes with line_maps_to_node=True."""
        finding = _make_finding(
            title="process_file missing guard",
            description="The process_file function should validate its input.",
            line_start=6,
            line_end=11,
        )
        result = validator.validate(finding, SAMPLE_PYTHON, "python")

        assert result.line_in_bounds is True
        assert result.line_maps_to_node is True

    def test_invalid_line_range_fails(self, validator: ASTGroundingValidator) -> None:
        """Finding at lines 100-105 fails with line_maps_to_node=False."""
        finding = _make_finding(
            title="process_file issue",
            description="process_file has a bug on line 100.",
            line_start=100,
            line_end=105,
        )
        result = validator.validate(finding, SAMPLE_PYTHON, "python")

        assert result.line_in_bounds is False
        assert result.line_maps_to_node is False

    def test_class_symbol_found(self, validator: ASTGroundingValidator) -> None:
        """Finding mentioning 'FileProcessor' at lines 13-21 passes."""
        finding = _make_finding(
            title="FileProcessor.run always returns empty list",
            description="The FileProcessor class run method never yields results.",
            line_start=13,
            line_end=21,
        )
        result = validator.validate(finding, SAMPLE_PYTHON, "python")

        assert result.symbol_exists is True
        assert result.line_in_bounds is True
        assert "FileProcessor" in result.symbols_found

    def test_nonexistent_symbol_fails(self, validator: ASTGroundingValidator) -> None:
        """Finding mentioning 'calculate_total' fails with symbol_exists=False."""
        finding = _make_finding(
            title="calculate_total produces wrong output",
            description="The calculate_total function returns incorrect values.",
            line_start=5,
            line_end=10,
        )
        result = validator.validate(finding, SAMPLE_PYTHON, "python")

        assert result.symbol_exists is False
        assert "calculate_total" not in result.symbols_found

    def test_import_validation(self, validator: ASTGroundingValidator) -> None:
        """'os' appears in symbols_found after parsing the sample source."""
        finding = _make_finding(
            title="os import unused",
            description="The os module is imported but not used.",
            line_start=1,
            line_end=1,
        )
        result = validator.validate(finding, SAMPLE_PYTHON, "python")

        assert "os" in result.symbols_found
        assert "Path" in result.symbols_found

    def test_overall_score(self, validator: ASTGroundingValidator) -> None:
        """Score is between 0.0 and 1.0 for a well-grounded finding."""
        finding = _make_finding(
            title="process_file error handling",
            description="process_file should handle IOError.",
            line_start=5,
            line_end=10,
        )
        result = validator.validate(finding, SAMPLE_PYTHON, "python")

        assert 0.0 <= result.score <= 1.0

    def test_unsupported_language_returns_neutral(
        self, validator: ASTGroundingValidator
    ) -> None:
        """Rust code returns score=0.5 (neutral; validator cannot check it)."""
        finding = _make_finding(
            title="main function too long",
            description="The main function exceeds 50 lines.",
            line_start=1,
            line_end=3,
        )
        result = validator.validate(finding, SAMPLE_RUST, "rust")

        assert result.score == pytest.approx(0.5)
        assert result.symbol_exists is True
        assert result.line_maps_to_node is True
        assert result.line_in_bounds is True
        assert result.passed

    def test_score_degrades_for_bad_line_bounds(
        self, validator: ASTGroundingValidator
    ) -> None:
        """Score is lower when the line range is completely out of bounds."""
        finding = _make_finding(
            title="process_file crash",
            description="process_file crashes at line 200.",
            line_start=200,
            line_end=205,
        )
        result = validator.validate(finding, SAMPLE_PYTHON, "python")

        # line_in_bounds=False forces score ≤ (0.0 + 0.3 + 1.0) / 3 = 0.433...
        assert result.score < 0.5

    def test_passed_property_true_when_score_gte_half(self) -> None:
        """GroundingResult.passed is True when score >= 0.5."""
        r = GroundingResult(
            symbol_exists=True,
            line_maps_to_node=True,
            line_in_bounds=True,
            score=0.5,
        )
        assert r.passed is True

    def test_passed_property_false_when_score_lt_half(self) -> None:
        """GroundingResult.passed is False when score < 0.5."""
        r = GroundingResult(
            symbol_exists=False,
            line_maps_to_node=False,
            line_in_bounds=False,
            score=0.1,
        )
        assert r.passed is False

    def test_syntax_error_returns_neutral(
        self, validator: ASTGroundingValidator
    ) -> None:
        """SyntaxError in source returns neutral score so pipeline is not blocked."""
        broken_source = "def broken(:\n    pass\n"
        finding = _make_finding(
            title="broken function issue",
            description="The broken function has a syntax error.",
            line_start=1,
            line_end=2,
        )
        result = validator.validate(finding, broken_source, "python")

        assert result.score == pytest.approx(0.5)
        assert result.passed
