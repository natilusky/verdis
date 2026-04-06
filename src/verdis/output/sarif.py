"""SARIF 2.1.0 output writer for Verdis findings.

Produces valid SARIF 2.1.0 JSON for integration with tools that
support the Static Analysis Results Format (OASIS standard).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

from verdis import __app_name__, __version__

if TYPE_CHECKING:
    from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)

# SARIF tool information constants
TOOL_NAME = __app_name__.upper()
TOOL_VERSION = __version__
TOOL_INFORMATION_URI = "https://github.com/verdis-dev/verdis"


def _path_to_uri(file_path: str) -> str:
    """Convert a file path to RFC 8089-compliant file:// URI.

    Handles both absolute and relative paths. For relative paths,
    uses them with a file: prefix. For absolute paths, converts
    to proper file:// URIs.

    Args:
        file_path: File path string (absolute or relative).

    Returns:
        RFC 8089-compliant file:// URI.
    """
    path = Path(file_path)

    # If relative, resolve relative to current working directory
    if not path.is_absolute():
        path = path.resolve()

    # Convert to URI using pathlib's as_uri() method
    return path.as_uri()


def write_findings_sarif(
    findings: list[Finding],
    output_path: str | Path,
    *,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
) -> Path:
    """Write findings to a SARIF 2.1.0 JSON file.

    Args:
        findings: List of Finding objects.
        output_path: Path for the output SARIF JSON file.
        start_time: Optional invocation start time (UTC).
        end_time: Optional invocation end time (UTC).

    Returns:
        Path to the written file.

    Raises:
        ValueError: If start_time or end_time are timezone-naive.
        OSError: If file I/O fails.
    """
    path = Path(output_path)

    if start_time is None:
        start_time = datetime.now(tz=timezone.utc)
    if end_time is None:
        end_time = datetime.now(tz=timezone.utc)

    if start_time.tzinfo is None:
        msg = "start_time must be timezone-aware"
        raise ValueError(msg)
    if end_time.tzinfo is None:
        msg = "end_time must be timezone-aware"
        raise ValueError(msg)

    # Build rules and result index
    rules = _build_rules(findings)
    rule_index = {r["id"]: i for i, r in enumerate(rules)}

    # Build artifacts
    artifacts = _build_artifacts(findings)
    artifact_index = {a["location"]["uri"]: i for i, a in enumerate(artifacts)}

    # Build results
    results = [_build_result(finding, rule_index, artifact_index) for finding in findings]

    # Build SARIF document
    sarif_doc = {
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/"
        "main/sarif-2.1/schema/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": TOOL_NAME,
                        "version": TOOL_VERSION,
                        "informationUri": TOOL_INFORMATION_URI,
                        "rules": rules,
                    }
                },
                "invocations": [
                    {
                        "startTimeUtc": start_time.isoformat(),
                        "endTimeUtc": end_time.isoformat(),
                        "executionSuccessful": True,
                    }
                ],
                "artifacts": artifacts,
                "results": results,
            }
        ],
    }

    try:
        path.write_text(json.dumps(sarif_doc, indent=2, default=str), encoding="utf-8")
    except OSError as e:
        msg = f"Failed to write SARIF output to {path}: {e}"
        logger.error("sarif_write_failed", path=str(path), error=str(e))
        raise OSError(msg) from e

    logger.info(
        "sarif_written",
        path=str(path),
        findings_count=len(findings),
        rules_count=len(rules),
    )
    return path


def _severity_to_sarif_level(severity: str) -> str:
    """Map Verdis severity to SARIF level.

    Args:
        severity: Verdis severity level.

    Returns:
        SARIF level string.
    """
    mapping: dict[str, str] = {
        "CRITICAL": "error",
        "HIGH": "error",
        "MEDIUM": "warning",
        "LOW": "note",
        "INFO": "note",
    }
    return mapping.get(severity, "note")


def _build_rules(findings: list[Finding]) -> list[dict[str, Any]]:
    """Build unique rules from findings.

    Args:
        findings: List of Finding objects.

    Returns:
        List of SARIF rule objects, deduplicated by rule_id.
    """
    rules_map: dict[str, dict[str, Any]] = {}

    for finding in findings:
        if finding.rule_id not in rules_map:
            rules_map[finding.rule_id] = {
                "id": finding.rule_id,
                "name": finding.rule_id,
                "shortDescription": {"text": finding.title},
                "fullDescription": {"text": finding.description},
                "defaultConfiguration": {"level": _severity_to_sarif_level(finding.severity)},
            }

    return list(rules_map.values())


def _build_result(
    finding: Finding, rule_index: dict[str, int], artifact_index: dict[str, int]
) -> dict[str, Any]:
    """Build a SARIF result object from a Finding.

    Args:
        finding: Finding object.
        rule_index: Mapping of rule_id to index in rules array.
        artifact_index: Mapping of artifact URI to index in artifacts array.

    Returns:
        SARIF result object.
    """
    message_parts = [finding.title]
    if finding.description:
        message_parts.append(finding.description)
    message_text = "\n\n".join(message_parts)

    # Convert file path to RFC 8089-compliant file:// URI
    file_uri = _path_to_uri(finding.file_path)

    result: dict[str, Any] = {
        "ruleId": finding.rule_id,
        "ruleIndex": rule_index.get(finding.rule_id, 0),
        "level": _severity_to_sarif_level(finding.severity),
        "message": {"text": message_text},
        "locations": [
            {
                "physicalLocation": {
                    "artifactLocation": {"uri": file_uri},
                    "region": {
                        "startLine": finding.line_start,
                        "endLine": finding.line_end,
                    },
                }
            }
        ],
        "fingerprints": {"verdis/v1": finding.fingerprint()},
        "properties": {
            "confidence": finding.confidence,
            "agent_name": finding.agent_name,
        },
    }

    # Add artifact reference if available
    if file_uri in artifact_index:
        result["locations"][0]["physicalLocation"]["artifactLocation"]["index"] = artifact_index[
            file_uri
        ]

    # Add optional properties
    if finding.suggestion:
        result["properties"]["suggestion"] = finding.suggestion
    if finding.evidence:
        result["properties"]["evidence"] = finding.evidence
    if finding.metadata:
        result["properties"]["metadata"] = finding.metadata

    return result


def _build_artifacts(findings: list[Finding]) -> list[dict[str, Any]]:
    """Build unique artifacts from findings.

    Args:
        findings: List of Finding objects.

    Returns:
        List of SARIF artifact objects, deduplicated by file path.
    """
    artifacts_set: dict[str, dict[str, Any]] = {}

    for finding in findings:
        # Convert file path to RFC 8089-compliant file:// URI
        file_uri = _path_to_uri(finding.file_path)
        if file_uri not in artifacts_set:
            artifacts_set[file_uri] = {
                "location": {"uri": file_uri},
                "sourceLanguage": _infer_language(finding.file_path),
            }

    return list(artifacts_set.values())


def _infer_language(file_path: str) -> str:
    """Infer source language from file path.

    Args:
        file_path: File path string.

    Returns:
        SARIF sourceLanguage identifier.
    """
    # Map extensions to SARIF language identifiers
    language_map: dict[str, str] = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".jsx": "javascript",
        ".java": "java",
        ".go": "go",
        ".rs": "rust",
        ".c": "c",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".cxx": "cpp",
        # .h files are ambiguous: could be C or C++, defaulting to c-or-cpp
        ".h": "c-or-cpp",
        ".hpp": "cpp",
        ".hxx": "cpp",
        ".cs": "csharp",
        ".rb": "ruby",
        ".php": "php",
        ".swift": "swift",
        ".kt": "kotlin",
        ".kts": "kotlin",
        ".scala": "scala",
        ".vue": "vue",
        ".svelte": "svelte",
        ".zig": "zig",
        ".nim": "nim",
        ".dart": "dart",
        ".groovy": "groovy",
        ".lua": "lua",
        ".r": "r",
        ".R": "r",
        ".jl": "julia",
        ".ex": "elixir",
        ".exs": "elixir",
        ".erl": "erlang",
        ".hrl": "erlang",
        ".clj": "clojure",
        ".cljs": "clojure",
        ".fs": "fsharp",
        ".fsx": "fsharp",
    }

    for ext, lang in language_map.items():
        if file_path.endswith(ext):
            return lang

    return "unknown"
