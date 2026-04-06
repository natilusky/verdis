"""JSON output writer for Verdis findings."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from verdis.models.finding import Finding


def write_findings_json(findings: list[Finding], output_path: str | Path) -> Path:
    """Write findings to a JSON file.

    Args:
        findings: List of Finding objects.
        output_path: Path for the output JSON file.

    Returns:
        Path to the written file.
    """
    path = Path(output_path)
    data = {
        "findings": [f.to_dict() for f in findings],
        "metadata": {
            "total": len(findings),
            "by_severity": _count_by(findings, "severity"),
            "by_confidence": _count_by(findings, "confidence"),
        },
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
    }
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return path


def _count_by(findings: list[Finding], field: str) -> dict[str, int]:
    """Count findings by a given field."""
    counts: dict[str, int] = {}
    for f in findings:
        val = getattr(f, field)
        counts[val] = counts.get(val, 0) + 1
    return counts
