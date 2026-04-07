# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false
"""Validation schema for code analysis findings.

Two-stage validation pipeline:
- Stage 1: Schema validation (Pydantic) - ensures correct types and required fields
- Stage 2: Evidence grounding - verifies findings are based on actual code

Includes JSON parsing with fallback strategies and Outlines
schema generation for constrained LLM decoding.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import structlog
from pydantic import ValidationError as PydanticValidationError

from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)

# VAL-003: Max JSON size limit to prevent resource exhaustion
MAX_JSON_SIZE = 1_000_000


@dataclass
class ValidationError:
    """Details about a validation failure."""

    finding_index: int
    stage: str  # "schema" or "evidence"
    message: str


class FindingValidator:
    """Two-stage finding validation with evidence grounding.

    Validates findings from LLM output using Pydantic schemas
    and fuzzy code evidence matching.
    """

    def __init__(self, project_root: Path | None = None) -> None:
        """Initialize the validator.

        Args:
            project_root: Root directory of the project for path resolution.
        """
        self.project_root = project_root or Path.cwd()

    def validate_findings(
        self,
        raw_json: str,
        source_code: str,
        file_path: str,
    ) -> tuple[list[Finding], list[ValidationError]]:
        """Parse and validate findings from LLM output.

        Performs both schema validation (Stage 1) and evidence grounding
        (Stage 2). Returns successful findings and a list of errors.

        Args:
            raw_json: Raw JSON string from LLM (may contain markdown blocks).
            source_code: Source code content for evidence verification.
            file_path: File path being analyzed (relative to project root).

        Returns:
            Tuple of (valid_findings, validation_errors).
        """
        valid_findings: list[Finding] = []
        errors: list[ValidationError] = []

        # Parse JSON with fallbacks
        try:
            data_list = self._parse_json(raw_json)
        except Exception as e:
            logger.warning(
                "json_parse_failed",
                error=str(e),
                raw_length=len(raw_json),
            )
            return [], [
                ValidationError(
                    finding_index=0,
                    stage="schema",
                    message=f"Failed to parse JSON: {e}",
                )
            ]

        # Stage 1: Schema validation
        for idx, data in enumerate(data_list):
            finding = self._validate_schema(data, file_path)
            if finding is None:
                # VAL-001: Append validation error to errors list
                errors.append(
                    ValidationError(
                        finding_index=idx,
                        stage="schema",
                        message="Pydantic validation failed for finding",
                    )
                )
                continue

            # Stage 2: Evidence grounding
            finding = self._validate_evidence(finding, source_code)
            valid_findings.append(finding)

        return valid_findings, errors

    def _parse_json(self, raw: str) -> list[dict[str, Any]]:
        """Extract JSON array from LLM response.

        Tries multiple strategies to extract JSON:
        1. Parse as-is (expecting a JSON array)
        2. Try to extract markdown code block
        3. Wrap in array if single object

        Args:
            raw: Raw response string from LLM.

        Returns:
            List of finding dictionaries.

        Raises:
            ValueError: If JSON exceeds MAX_JSON_SIZE.
            json.JSONDecodeError: If all parsing strategies fail.
        """
        raw = raw.strip()

        # VAL-003: Check JSON size limit to prevent resource exhaustion
        if len(raw) > MAX_JSON_SIZE:
            msg = f"JSON input exceeds maximum size: {len(raw)} > {MAX_JSON_SIZE}"
            raise ValueError(msg)

        # Strategy 1: Try parsing as-is
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return cast("list[dict[str, Any]]", parsed)
            if isinstance(parsed, dict):
                return [cast("dict[str, Any]", parsed)]
            msg = "JSON is not a dict or list"
            raise json.JSONDecodeError(msg, raw, 0)
        except json.JSONDecodeError:
            pass

        # Strategy 2: Try to extract markdown code block
        code_block_match = re.search(
            r"```(?:json)?\s*\n([\s\S]*?)\n```",
            raw,
        )
        if code_block_match:
            try:
                block_content = code_block_match.group(1).strip()
                parsed = json.loads(block_content)
                if isinstance(parsed, list):
                    return cast("list[dict[str, Any]]", parsed)
                if isinstance(parsed, dict):
                    return [cast("dict[str, Any]", parsed)]
            except json.JSONDecodeError:
                pass

        # Strategy 3: Try to find JSON array using bracket counting
        json_array_str = self._extract_json_array(raw)
        if json_array_str:
            try:
                parsed = json.loads(json_array_str)
                if isinstance(parsed, list):
                    return cast("list[dict[str, Any]]", parsed)
                if isinstance(parsed, dict):
                    return [cast("dict[str, Any]", parsed)]
            except json.JSONDecodeError:
                pass

        # All strategies failed
        msg = "Could not extract valid JSON from response"
        raise json.JSONDecodeError(msg, raw, 0)

    def _extract_json_array(self, text: str) -> str | None:
        """Extract JSON array using balanced bracket counting.

        Finds the first '[' and counts brackets to locate its
        matching ']'. More reliable than greedy regex for nested JSON.

        VAL-005: Fixes greedy regex issue by using balanced
        bracket counting approach.

        Args:
            text: Text potentially containing JSON array.

        Returns:
            JSON array string if found, None otherwise.
        """
        start_idx = text.find("[")
        if start_idx == -1:
            return None

        bracket_count = 0
        in_string = False
        escape_next = False

        for i in range(start_idx, len(text)):
            char = text[i]

            if escape_next:
                escape_next = False
                continue

            if char == "\\":
                escape_next = True
                continue

            if char == '"' and not escape_next:
                in_string = not in_string
                continue

            if in_string:
                continue

            if char == "[":
                bracket_count += 1
            elif char == "]":
                bracket_count -= 1
                if bracket_count == 0:
                    return text[start_idx : i + 1]

        return None

    def _validate_schema(
        self,
        data: dict[str, Any],
        file_path: str,
    ) -> Finding | None:
        """Stage 1: Pydantic schema validation.

        Validates required fields, types, and constraints
        defined in the Finding model.

        Args:
            data: Dictionary to validate.
            file_path: File path for context in error messages.

        Returns:
            Validated Finding, or None if validation failed.
        """
        try:
            finding = Finding.model_validate(data)
            logger.debug(
                "finding_schema_valid",
                title=finding.title,
                file_path=file_path,
            )
            return finding
        except PydanticValidationError as e:
            logger.warning(
                "finding_schema_invalid",
                file_path=file_path,
                error_count=len(e.errors()),
                first_error=str(e.errors()[0]) if e.errors() else "unknown",
            )
            return None

    def _validate_evidence(
        self,
        finding: Finding,
        source_code: str,
    ) -> Finding:
        """Stage 2: Evidence grounding validation.

        Verifies that line bounds are valid and evidence
        snippets actually exist in the source code. Downgrades
        confidence if evidence cannot be grounded.

        Args:
            finding: Finding to validate.
            source_code: Source code to check against.

        Returns:
            Finding with adjusted confidence if needed.
        """
        # Check line bounds
        lines_in_source = len(source_code.splitlines())
        bounds_ok = self._check_line_bounds(finding, source_code)

        if not bounds_ok:
            logger.warning(
                "finding_line_bounds_invalid",
                title=finding.title,
                line_start=finding.line_start,
                line_end=finding.line_end,
                source_lines=lines_in_source,
            )
            return self._adjust_confidence(finding, False)

        # Check evidence exists
        if finding.evidence:
            evidence_ok = self._check_evidence_exists(
                finding.evidence,
                source_code,
            )
            if not evidence_ok:
                logger.warning(
                    "finding_evidence_not_grounded",
                    title=finding.title,
                    evidence_length=len(finding.evidence),
                )
                finding = self._adjust_confidence(finding, False)
            else:
                logger.debug(
                    "finding_evidence_grounded",
                    title=finding.title,
                )
        else:
            logger.debug(
                "finding_no_evidence",
                title=finding.title,
            )

        return finding

    def _check_line_bounds(
        self,
        finding: Finding,
        source_code: str,
    ) -> bool:
        """Verify line numbers are within source bounds.

        Args:
            finding: Finding to check.
            source_code: Source code content.

        Returns:
            True if bounds are valid, False otherwise.
        """
        lines = source_code.splitlines()
        total_lines = len(lines)

        if finding.line_start < 1 or finding.line_start > total_lines:
            return False
        if finding.line_end < 1 or finding.line_end > total_lines:
            return False

        return not finding.line_start > finding.line_end

    def _check_evidence_exists(
        self,
        evidence: str,
        source_code: str,
    ) -> bool:
        """Fuzzy check if evidence snippet exists in source.

        Normalizes whitespace and handles minor formatting
        differences to detect if the evidence appears in
        the source code.

        Args:
            evidence: Code snippet from finding.
            source_code: Full source code content.

        Returns:
            True if evidence found (exact or fuzzy), False otherwise.
        """
        if not evidence or not evidence.strip():
            return True

        # Exact match first
        if evidence in source_code:
            return True

        # Normalize whitespace for fuzzy matching
        def normalize(text: str) -> str:
            """Normalize whitespace for comparison."""
            # Remove leading/trailing whitespace, collapse internal whitespace
            return re.sub(r"\s+", " ", text.strip())

        normalized_evidence = normalize(evidence)
        normalized_source = normalize(source_code)

        # Check normalized match
        if normalized_evidence in normalized_source:
            return True

        # Try substring with relaxed matching (at least 70% of evidence)
        # VAL-004: Change floor from 10 to 3 to allow shorter evidence
        min_match_length = max(3, len(normalized_evidence) * 7 // 10)
        lines = evidence.splitlines()

        for line in lines:
            normalized_line = normalize(line)
            if len(normalized_line) >= min_match_length and normalized_line in normalized_source:
                return True

        return False

    def _adjust_confidence(
        self,
        finding: Finding,
        grounded: bool,
    ) -> Finding:
        """Downgrade confidence if evidence is not grounded.

        Uses Pydantic validation to ensure confidence field
        adheres to the Literal constraint.

        Args:
            finding: Finding to adjust.
            grounded: Whether evidence was successfully grounded.

        Returns:
            Finding with potentially downgraded confidence.
        """
        if grounded:
            return finding

        # Map current confidence down one level
        confidence_scale = ["Verified", "Likely", "Possible", "Uncertain"]
        current_idx = confidence_scale.index(finding.confidence)
        new_idx = min(current_idx + 1, len(confidence_scale) - 1)

        new_confidence = confidence_scale[new_idx]
        if new_confidence != finding.confidence:
            logger.info(
                "confidence_downgraded",
                title=finding.title,
                old_confidence=finding.confidence,
                new_confidence=new_confidence,
            )

        # VAL-002: Use model_validate instead of model_construct
        # to ensure confidence field is validated against Literal
        updated_data = finding.model_dump()
        updated_data["confidence"] = new_confidence
        return Finding.model_validate(updated_data)


def get_finding_json_schema() -> dict[str, Any]:
    """Get JSON schema for Finding model (Outlines-compatible).

    Generates a JSON schema from the Finding Pydantic model
    that can be used for constrained LLM decoding.

    Returns:
        JSON schema dictionary.
    """
    schema = Finding.model_json_schema()

    # Ensure the schema is serializable and compatible with Outlines
    # Remove potentially problematic schema features
    if "$defs" in schema:
        schema.pop("$defs", None)

    return schema


def get_outlines_schema() -> str:
    """Get the JSON schema as a string for Outlines constrained decoding.

    Returns the Finding model's JSON schema as a compact JSON string
    suitable for passing to Outlines' constrained generation.

    Returns:
        JSON schema as string.
    """
    schema = get_finding_json_schema()
    return json.dumps(schema, separators=(",", ":"))
