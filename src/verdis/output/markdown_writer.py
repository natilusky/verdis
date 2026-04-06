"""Markdown output writer for Verdis findings."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from verdis.models.finding import Finding

# Severity display order — single source of truth for markdown output
SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
SEVERITY_MARKERS = {
    "CRITICAL": "!!!",
    "HIGH": "!!",
    "MEDIUM": "!",
    "LOW": "-",
    "INFO": "i",
}


def _escape_markdown(text: str) -> str:
    """Escape special markdown characters in text.

    Args:
        text: Raw text that may contain markdown special chars.

    Returns:
        Text with special characters escaped.
    """
    # Escape pipe characters (break tables) and backticks
    return text.replace("|", "\\|").replace("`", "\\`")


def write_findings_markdown(findings: list[Finding], output_path: str | Path) -> Path:
    """Write findings to a Markdown report.

    Args:
        findings: List of Finding objects.
        output_path: Path for the output Markdown file.

    Returns:
        Path to the written file.
    """
    path = Path(output_path)
    lines: list[str] = []

    lines.append("# Verdis Analysis Report\n")
    lines.append(f"Generated: {datetime.now(tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}\n")
    lines.append(f"Total findings: {len(findings)}\n")

    # Summary table
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1

    lines.append("\n## Summary\n")
    lines.append("| Severity | Count |")
    lines.append("|----------|-------|")
    for sev in SEVERITY_ORDER:
        count = counts.get(sev, 0)
        if count > 0:
            lines.append(f"| {sev} | {count} |")

    # Findings by file
    by_file: dict[str, list[Finding]] = {}
    for f in findings:
        by_file.setdefault(f.file_path, []).append(f)

    lines.append("\n## Findings\n")
    for file_path, file_findings in sorted(by_file.items()):
        lines.append(f"\n### {_escape_markdown(file_path)}\n")
        for f in sorted(file_findings, key=lambda x: x.line_start):
            marker = SEVERITY_MARKERS.get(f.severity, "-")
            title = _escape_markdown(f.title)
            desc = _escape_markdown(f.description)
            lines.append(
                f"**[{marker}] {title}** (L{f.line_start}-{f.line_end})"
            )
            lines.append(
                f"- Severity: {f.severity} | Confidence: {f.confidence}"
                f" | Rule: {f.rule_id}"
            )
            lines.append(f"- {desc}")
            if f.suggestion:
                lines.append(
                    f"- Suggestion: {_escape_markdown(f.suggestion)}"
                )
            lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path
