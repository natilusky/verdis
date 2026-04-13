"""Performance benchmark tests using pytest-benchmark.

Measures latency for key operations: dedup pipeline, search indexing,
output formatting. Run with: uv run pytest tests/unit/test_benchmarks.py --benchmark-only
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from verdis.engine.dedup import deduplicate
from verdis.models.finding import Finding
from verdis.output.json_writer import write_findings_json
from verdis.output.markdown_writer import write_findings_markdown


def _generate_findings(n: int) -> list[Finding]:
    """Generate n synthetic findings for benchmarking."""
    severities = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    confidences = ["Verified", "Likely", "Possible", "Uncertain"]
    return [
        Finding(
            file_path=f"src/module_{i % 10}/file_{i % 50}.py",
            line_start=(i % 100) + 1,
            line_end=(i % 100) + 5,
            severity=severities[i % 5],
            confidence=confidences[i % 4],
            title=f"Finding {i}: test issue in module {i % 10}",
            description=f"Description for finding {i}",
            evidence=f"code_line_{i}()",
            rule_id=f"TST{i % 100:03d}",
            agent_name=["cto", "secops", "qa"][i % 3],
            timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        )
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# Fixture sets: small / medium / large
# ---------------------------------------------------------------------------

SMALL_FINDINGS = _generate_findings(10)
MEDIUM_FINDINGS = _generate_findings(100)
LARGE_FINDINGS = _generate_findings(500)


@pytest.mark.benchmark(group="dedup")
class TestDedupBenchmarks:
    def test_dedup_small(self, benchmark) -> None:
        """Dedup pipeline on 10 findings."""
        benchmark(deduplicate, SMALL_FINDINGS)

    def test_dedup_medium(self, benchmark) -> None:
        """Dedup pipeline on 100 findings."""
        benchmark(deduplicate, MEDIUM_FINDINGS)

    def test_dedup_large(self, benchmark) -> None:
        """Dedup pipeline on 500 findings."""
        benchmark(deduplicate, LARGE_FINDINGS)


@pytest.mark.benchmark(group="output-json")
class TestJsonOutputBenchmarks:
    def test_json_small(self, benchmark, tmp_path) -> None:
        """JSON output for 10 findings."""
        path = tmp_path / "out.json"
        benchmark(write_findings_json, SMALL_FINDINGS, path)

    def test_json_medium(self, benchmark, tmp_path) -> None:
        """JSON output for 100 findings."""
        path = tmp_path / "out.json"
        benchmark(write_findings_json, MEDIUM_FINDINGS, path)

    def test_json_large(self, benchmark, tmp_path) -> None:
        """JSON output for 500 findings."""
        path = tmp_path / "out.json"
        benchmark(write_findings_json, LARGE_FINDINGS, path)


@pytest.mark.benchmark(group="output-markdown")
class TestMarkdownOutputBenchmarks:
    def test_markdown_small(self, benchmark, tmp_path) -> None:
        """Markdown output for 10 findings."""
        path = tmp_path / "out.md"
        benchmark(write_findings_markdown, SMALL_FINDINGS, path)

    def test_markdown_medium(self, benchmark, tmp_path) -> None:
        """Markdown output for 100 findings."""
        path = tmp_path / "out.md"
        benchmark(write_findings_markdown, MEDIUM_FINDINGS, path)

    def test_markdown_large(self, benchmark, tmp_path) -> None:
        """Markdown output for 500 findings."""
        path = tmp_path / "out.md"
        benchmark(write_findings_markdown, LARGE_FINDINGS, path)


@pytest.mark.benchmark(group="finding-creation")
class TestFindingBenchmarks:
    def test_finding_fingerprint(self, benchmark) -> None:
        """Finding.fingerprint() latency."""
        f = SMALL_FINDINGS[0]
        benchmark(f.fingerprint)

    def test_finding_to_dict(self, benchmark) -> None:
        """Finding.to_dict() serialization latency."""
        f = SMALL_FINDINGS[0]
        benchmark(f.to_dict)
