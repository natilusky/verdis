"""Tests for search benchmarking utilities."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from verdis.search.benchmark import (
    BenchmarkResult,
    benchmark_bm25,
    benchmark_incremental_indexing,
    benchmark_indexing,
    benchmark_search,
    benchmark_vector,
)
from verdis.search.indexer import IndexStats
from verdis.search.models import SearchResult


def _result(
    chunk_id: str,
    score: float = 1.0,
    source: str = "bm25",
    file_path: str = "src/main.py",
) -> SearchResult:
    """Create a test SearchResult."""
    return SearchResult(
        file_path=file_path,
        start_line=1,
        end_line=10,
        content=f"content for {chunk_id}",
        score=score,
        source=source,
        chunk_id=chunk_id,
    )


def _mock_pipeline(
    search_results: list[SearchResult] | None = None,
) -> MagicMock:
    """Create a mock SearchPipeline."""
    mock = MagicMock()
    mock.search = AsyncMock(return_value=search_results or [])
    return mock


def _mock_bm25(
    search_results: list[SearchResult] | None = None,
) -> MagicMock:
    """Create a mock BM25Search."""
    mock = MagicMock()
    mock.search = AsyncMock(return_value=search_results or [])
    return mock


def _mock_vector(
    search_results: list[SearchResult] | None = None,
) -> MagicMock:
    """Create a mock VectorSearch."""
    mock = MagicMock()
    mock.search = AsyncMock(return_value=search_results or [])
    return mock


def _mock_indexer(
    build_stats: IndexStats | None = None,
    update_stats: IndexStats | None = None,
) -> MagicMock:
    """Create a mock CodeIndexer."""
    if build_stats is None:
        build_stats = IndexStats()
        build_stats.files_scanned = 10
        build_stats.files_indexed = 8
        build_stats.chunks_created = 100
        build_stats.embeddings_generated = 100
        build_stats.files_skipped = 2
    if update_stats is None:
        update_stats = IndexStats()
        update_stats.files_scanned = 10
        update_stats.files_indexed = 2
        update_stats.chunks_created = 20
        update_stats.embeddings_generated = 20
        update_stats.files_skipped = 8

    mock = MagicMock()
    mock.build_index = AsyncMock(return_value=build_stats)
    mock.update_index = AsyncMock(return_value=update_stats)
    return mock


# ---------------------------------------------------------------------------
# BenchmarkResult validation
# ---------------------------------------------------------------------------


class TestBenchmarkResult:
    """Test BenchmarkResult dataclass."""

    def test_result_fields(self):
        """BenchmarkResult has all required fields."""
        result = BenchmarkResult(
            name="test",
            iterations=10,
            total_ms=100.0,
            avg_ms=10.0,
            min_ms=5.0,
            max_ms=20.0,
            details={"key": "value"},
        )
        assert result.name == "test"
        assert result.iterations == 10
        assert result.total_ms == 100.0
        assert result.avg_ms == 10.0
        assert result.min_ms == 5.0
        assert result.max_ms == 20.0
        assert result.details == {"key": "value"}

    def test_result_default_details(self):
        """BenchmarkResult details defaults to empty dict."""
        result = BenchmarkResult(
            name="test",
            iterations=1,
            total_ms=10.0,
            avg_ms=10.0,
            min_ms=10.0,
            max_ms=10.0,
        )
        assert result.details == {}

    def test_result_non_negative_times(self):
        """All time fields should be non-negative."""
        result = BenchmarkResult(
            name="test",
            iterations=5,
            total_ms=0.0,
            avg_ms=0.0,
            min_ms=0.0,
            max_ms=0.0,
        )
        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0


# ---------------------------------------------------------------------------
# benchmark_search
# ---------------------------------------------------------------------------


class TestBenchmarkSearch:
    """Test benchmark_search function."""

    @pytest.mark.asyncio
    async def test_benchmark_search_returns_result(self):
        """benchmark_search returns BenchmarkResult."""
        pipeline = _mock_pipeline([_result("A", 5.0, "fused")])
        result = await benchmark_search(
            pipeline,
            ["query1", "query2"],
            iterations=2,
            limit=10,
        )

        assert isinstance(result, BenchmarkResult)
        assert result.name == "search_pipeline"
        assert result.iterations == 4  # 2 queries * 2 iterations
        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_search_correct_fields(self):
        """benchmark_search includes correct details."""
        pipeline = _mock_pipeline([_result("A", 5.0, "fused")])
        result = await benchmark_search(
            pipeline,
            ["q1", "q2"],
            iterations=2,
            limit=5,
        )

        assert result.details["queries"] == 2
        assert result.details["limit"] == 5

    @pytest.mark.asyncio
    async def test_benchmark_search_empty_queries(self):
        """benchmark_search handles empty query list."""
        pipeline = _mock_pipeline([])
        result = await benchmark_search(pipeline, [])

        assert result.iterations == 0
        assert result.total_ms == 0.0
        assert result.avg_ms == 0.0
        assert result.min_ms == 0.0
        assert result.max_ms == 0.0

    @pytest.mark.asyncio
    async def test_benchmark_search_single_query(self):
        """benchmark_search works with single query."""
        pipeline = _mock_pipeline([_result("A", 5.0, "fused")])
        result = await benchmark_search(pipeline, ["single query"])

        assert result.iterations == 10  # default iterations
        assert result.details["queries"] == 1

    @pytest.mark.asyncio
    async def test_benchmark_search_calls_pipeline(self):
        """benchmark_search calls pipeline.search for each query."""
        pipeline = _mock_pipeline([_result("A", 5.0, "fused")])
        queries = ["q1", "q2"]
        iterations = 2

        await benchmark_search(pipeline, queries, iterations=iterations)

        # Should call search iterations * len(queries) times
        assert pipeline.search.call_count == len(queries) * iterations


# ---------------------------------------------------------------------------
# benchmark_bm25
# ---------------------------------------------------------------------------


class TestBenchmarkBM25:
    """Test benchmark_bm25 function."""

    @pytest.mark.asyncio
    async def test_benchmark_bm25_returns_result(self):
        """benchmark_bm25 returns BenchmarkResult."""
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        result = await benchmark_bm25(bm25, ["query1", "query2"])

        assert isinstance(result, BenchmarkResult)
        assert result.name == "bm25_search"
        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_bm25_correct_iterations(self):
        """benchmark_bm25 reports correct iteration count."""
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        queries = ["q1", "q2", "q3"]
        iterations = 5

        result = await benchmark_bm25(bm25, queries, iterations=iterations)

        # iterations * queries count
        assert result.iterations == len(queries) * iterations

    @pytest.mark.asyncio
    async def test_benchmark_bm25_empty_queries(self):
        """benchmark_bm25 handles empty query list."""
        bm25 = _mock_bm25([])
        result = await benchmark_bm25(bm25, [])

        assert result.iterations == 0
        assert result.total_ms == 0.0

    @pytest.mark.asyncio
    async def test_benchmark_bm25_calls_search(self):
        """benchmark_bm25 calls bm25.search for each query."""
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        queries = ["q1", "q2"]
        iterations = 3

        await benchmark_bm25(bm25, queries, iterations=iterations)

        assert bm25.search.call_count == len(queries) * iterations


# ---------------------------------------------------------------------------
# benchmark_vector
# ---------------------------------------------------------------------------


class TestBenchmarkVector:
    """Test benchmark_vector function."""

    @pytest.mark.asyncio
    async def test_benchmark_vector_returns_result(self):
        """benchmark_vector returns BenchmarkResult."""
        vector = _mock_vector([_result("A", 0.9, "vector")])
        result = await benchmark_vector(vector, ["query1"])

        assert isinstance(result, BenchmarkResult)
        assert result.name == "vector_search"
        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_vector_correct_iterations(self):
        """benchmark_vector reports correct iteration count."""
        vector = _mock_vector([_result("A", 0.9, "vector")])
        queries = ["q1", "q2"]
        iterations = 4

        result = await benchmark_vector(vector, queries, iterations=iterations)

        assert result.iterations == len(queries) * iterations

    @pytest.mark.asyncio
    async def test_benchmark_vector_empty_queries(self):
        """benchmark_vector handles empty query list."""
        vector = _mock_vector([])
        result = await benchmark_vector(vector, [])

        assert result.iterations == 0
        assert result.total_ms == 0.0
        assert result.min_ms == 0.0
        assert result.max_ms == 0.0

    @pytest.mark.asyncio
    async def test_benchmark_vector_calls_search(self):
        """benchmark_vector calls vector.search for each query."""
        vector = _mock_vector([_result("A", 0.9, "vector")])
        queries = ["q1", "q2", "q3"]
        iterations = 2

        await benchmark_vector(vector, queries, iterations=iterations)

        assert vector.search.call_count == len(queries) * iterations


# ---------------------------------------------------------------------------
# benchmark_indexing
# ---------------------------------------------------------------------------


class TestBenchmarkIndexing:
    """Test benchmark_indexing function."""

    @pytest.mark.asyncio
    async def test_benchmark_indexing_returns_result(self):
        """benchmark_indexing returns BenchmarkResult."""
        indexer = _mock_indexer()
        result = await benchmark_indexing(indexer)

        assert isinstance(result, BenchmarkResult)
        assert result.name == "full_index_build"
        assert result.iterations == 1
        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_indexing_includes_stats(self):
        """benchmark_indexing includes indexing statistics."""
        stats = IndexStats()
        stats.files_scanned = 20
        stats.files_indexed = 18
        stats.chunks_created = 250
        stats.embeddings_generated = 250
        stats.files_skipped = 2
        indexer = _mock_indexer(build_stats=stats)

        result = await benchmark_indexing(indexer)

        assert result.details["files_scanned"] == 20
        assert result.details["files_indexed"] == 18
        assert result.details["chunks_created"] == 250
        assert result.details["embeddings_generated"] == 250

    @pytest.mark.asyncio
    async def test_benchmark_indexing_single_iteration(self):
        """benchmark_indexing always has 1 iteration."""
        indexer = _mock_indexer()
        result = await benchmark_indexing(indexer)

        assert result.iterations == 1

    @pytest.mark.asyncio
    async def test_benchmark_indexing_calls_build_index(self):
        """benchmark_indexing calls indexer.build_index."""
        indexer = _mock_indexer()

        await benchmark_indexing(indexer)

        indexer.build_index.assert_awaited_once()


# ---------------------------------------------------------------------------
# benchmark_incremental_indexing
# ---------------------------------------------------------------------------


class TestBenchmarkIncrementalIndexing:
    """Test benchmark_incremental_indexing function."""

    @pytest.mark.asyncio
    async def test_benchmark_incremental_returns_result(self):
        """benchmark_incremental_indexing returns BenchmarkResult."""
        indexer = _mock_indexer()
        result = await benchmark_incremental_indexing(indexer)

        assert isinstance(result, BenchmarkResult)
        assert result.name == "incremental_index_update"
        assert result.iterations == 1
        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_incremental_includes_stats(self):
        """benchmark_incremental_indexing includes update statistics."""
        stats = IndexStats()
        stats.files_scanned = 20
        stats.files_indexed = 2
        stats.chunks_created = 20
        stats.embeddings_generated = 20
        stats.files_skipped = 18
        indexer = _mock_indexer(update_stats=stats)

        result = await benchmark_incremental_indexing(indexer)

        assert result.details["files_scanned"] == 20
        assert result.details["files_indexed"] == 2
        assert result.details["files_skipped"] == 18

    @pytest.mark.asyncio
    async def test_benchmark_incremental_single_iteration(self):
        """benchmark_incremental_indexing always has 1 iteration."""
        indexer = _mock_indexer()
        result = await benchmark_incremental_indexing(indexer)

        assert result.iterations == 1

    @pytest.mark.asyncio
    async def test_benchmark_incremental_calls_update_index(self):
        """benchmark_incremental_indexing calls indexer.update_index."""
        indexer = _mock_indexer()

        await benchmark_incremental_indexing(indexer)

        indexer.update_index.assert_awaited_once()


# ---------------------------------------------------------------------------
# Non-negative times validation
# ---------------------------------------------------------------------------


class TestBenchmarkTimesNonNegative:
    """Test that all benchmark functions return non-negative times."""

    @pytest.mark.asyncio
    async def test_benchmark_search_times_non_negative(self):
        """All times in search benchmark are non-negative."""
        pipeline = _mock_pipeline([_result("A", 5.0, "fused")])
        result = await benchmark_search(pipeline, ["q1"])

        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_bm25_times_non_negative(self):
        """All times in BM25 benchmark are non-negative."""
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        result = await benchmark_bm25(bm25, ["q1"])

        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_vector_times_non_negative(self):
        """All times in vector benchmark are non-negative."""
        vector = _mock_vector([_result("A", 0.9, "vector")])
        result = await benchmark_vector(vector, ["q1"])

        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_indexing_times_non_negative(self):
        """All times in indexing benchmark are non-negative."""
        indexer = _mock_indexer()
        result = await benchmark_indexing(indexer)

        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0

    @pytest.mark.asyncio
    async def test_benchmark_incremental_times_non_negative(self):
        """All times in incremental benchmark are non-negative."""
        indexer = _mock_indexer()
        result = await benchmark_incremental_indexing(indexer)

        assert result.total_ms >= 0
        assert result.avg_ms >= 0
        assert result.min_ms >= 0
        assert result.max_ms >= 0


# ---------------------------------------------------------------------------
# Consensus & Finding benchmarks
# ---------------------------------------------------------------------------

from verdis.agents.consensus import ConsensusVoter
from verdis.models.finding import Finding


def _generate_findings(n: int) -> list[Finding]:
    """Generate n synthetic findings for benchmarking."""
    agents = ["cto", "secops", "qa"]
    rules = ["SEC001", "ARCH001", "ERR001", "PERF001", "QA001"]
    findings = []
    for i in range(n):
        findings.append(
            Finding(
                file_path=f"file_{i % 10}.py",
                line_start=(i % 100) + 1,
                line_end=(i % 100) + 5,
                severity=["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"][i % 5],
                confidence=["Verified", "Likely", "Possible", "Uncertain"][i % 4],
                title=f"Finding {i}",
                description=f"Description for finding {i}",
                agent_name=agents[i % 3],
                rule_id=rules[i % 5],
            )
        )
    return findings


@pytest.mark.benchmark
class TestConsensusAndFindingBenchmarks:
    """Benchmark tests for consensus voting and finding operations."""

    def test_bench_consensus_voting_100_findings(self, benchmark):
        """Benchmark ConsensusVoter.vote with 100 findings."""
        findings = _generate_findings(100)
        voter = ConsensusVoter()
        benchmark(voter.vote, findings)

    def test_bench_consensus_voting_1000_findings(self, benchmark):
        """Benchmark ConsensusVoter.vote with 1000 findings (stress test)."""
        findings = _generate_findings(1000)
        voter = ConsensusVoter()
        benchmark(voter.vote, findings)

    def test_bench_finding_serialization(self, benchmark):
        """Benchmark Finding.to_dict() serialization."""
        finding = _generate_findings(1)[0]
        benchmark(finding.to_dict)

    def test_bench_finding_fingerprint(self, benchmark):
        """Benchmark Finding.fingerprint() hash generation."""
        finding = _generate_findings(1)[0]
        benchmark(finding.fingerprint)
