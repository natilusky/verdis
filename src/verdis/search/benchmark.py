# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
"""Search benchmarking utilities.

Measures indexing speed, search latency, and incremental update
performance for the hybrid search pipeline.
"""

from __future__ import annotations

import dataclasses
import time
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.search.bm25 import BM25Search
    from verdis.search.indexer import CodeIndexer
    from verdis.search.pipeline import SearchPipeline
    from verdis.search.vector import VectorSearch

logger = structlog.get_logger(__name__)


@dataclasses.dataclass
class BenchmarkResult:
    """Results from a benchmark run.

    Attributes:
        name: Benchmark name.
        iterations: Number of iterations.
        total_ms: Total time in milliseconds.
        avg_ms: Average time per iteration.
        min_ms: Minimum time.
        max_ms: Maximum time.
        details: Additional benchmark-specific data.
    """

    name: str
    iterations: int
    total_ms: float
    avg_ms: float
    min_ms: float
    max_ms: float
    details: dict[str, object] = dataclasses.field(default_factory=dict)


async def benchmark_search(
    pipeline: SearchPipeline,
    queries: list[str],
    iterations: int = 10,
    limit: int = 10,
) -> BenchmarkResult:
    """Benchmark search latency across multiple queries.

    Caller should construct and inject a fully-initialized SearchPipeline
    with configured BM25 and vector search backends. This function measures
    end-to-end latency including RRF fusion.

    Args:
        pipeline: SearchPipeline to benchmark (caller responsibility to initialize).
        queries: List of query strings.
        iterations: Number of times to run each query.
        limit: Max results per query.

    Returns:
        BenchmarkResult with latency statistics.
    """
    times: list[float] = []

    for _i in range(iterations):
        for query in queries:
            start = time.monotonic()
            await pipeline.search(query, limit=limit)
            elapsed = (time.monotonic() - start) * 1000
            times.append(elapsed)

    total = sum(times)
    return BenchmarkResult(
        name="search_pipeline",
        iterations=len(times),
        total_ms=round(total, 2),
        avg_ms=round(total / len(times), 2) if times else 0,
        min_ms=round(min(times), 2) if times else 0,
        max_ms=round(max(times), 2) if times else 0,
        details={"queries": len(queries), "limit": limit},
    )


async def benchmark_bm25(
    bm25: BM25Search,
    queries: list[str],
    iterations: int = 10,
) -> BenchmarkResult:
    """Benchmark BM25 search latency.

    Caller should construct and inject a fully-initialized BM25Search instance
    with indexed data. This function measures keyword search latency in isolation.

    Args:
        bm25: BM25Search instance (caller responsibility to initialize).
        queries: Query strings.
        iterations: Repetitions per query.

    Returns:
        BenchmarkResult with latency statistics.
    """
    times: list[float] = []

    for _i in range(iterations):
        for query in queries:
            start = time.monotonic()
            await bm25.search(query, limit=10)
            elapsed = (time.monotonic() - start) * 1000
            times.append(elapsed)

    total = sum(times)
    return BenchmarkResult(
        name="bm25_search",
        iterations=len(times),
        total_ms=round(total, 2),
        avg_ms=round(total / len(times), 2) if times else 0,
        min_ms=round(min(times), 2) if times else 0,
        max_ms=round(max(times), 2) if times else 0,
    )


async def benchmark_vector(
    vector: VectorSearch,
    queries: list[str],
    iterations: int = 10,
) -> BenchmarkResult:
    """Benchmark vector search latency.

    Caller should construct and inject a fully-initialized VectorSearch instance
    with embeddings. This function measures semantic search latency in isolation.

    Args:
        vector: VectorSearch instance (caller responsibility to initialize).
        queries: Query strings.
        iterations: Repetitions per query.

    Returns:
        BenchmarkResult with latency statistics.
    """
    times: list[float] = []

    for _i in range(iterations):
        for query in queries:
            start = time.monotonic()
            await vector.search(query, k=10)
            elapsed = (time.monotonic() - start) * 1000
            times.append(elapsed)

    total = sum(times)
    return BenchmarkResult(
        name="vector_search",
        iterations=len(times),
        total_ms=round(total, 2),
        avg_ms=round(total / len(times), 2) if times else 0,
        min_ms=round(min(times), 2) if times else 0,
        max_ms=round(max(times), 2) if times else 0,
    )


async def benchmark_indexing(
    indexer: CodeIndexer,
) -> BenchmarkResult:
    """Benchmark full index build speed.

    Caller should construct and inject a CodeIndexer pointed at the target codebase.
    This function measures the time to perform a complete index build from scratch.

    Args:
        indexer: CodeIndexer instance (caller responsibility to initialize).

    Returns:
        BenchmarkResult with indexing statistics including files scanned,
        indexed, chunks created, and embeddings generated.
    """
    start = time.monotonic()
    stats = await indexer.build_index()
    elapsed = (time.monotonic() - start) * 1000

    return BenchmarkResult(
        name="full_index_build",
        iterations=1,
        total_ms=round(elapsed, 2),
        avg_ms=round(elapsed, 2),
        min_ms=round(elapsed, 2),
        max_ms=round(elapsed, 2),
        details={
            "files_scanned": stats.files_scanned,
            "files_indexed": stats.files_indexed,
            "chunks_created": stats.chunks_created,
            "embeddings_generated": stats.embeddings_generated,
        },
    )


async def benchmark_incremental_indexing(
    indexer: CodeIndexer,
) -> BenchmarkResult:
    """Benchmark incremental index update speed.

    Assumes the index was already built. An incremental update with
    no changes should be significantly faster than a full build.

    Caller should construct and inject a CodeIndexer with an existing index.
    This measures the delta-sync performance.

    Args:
        indexer: CodeIndexer with existing index (caller responsibility to build).

    Returns:
        BenchmarkResult with incremental update statistics including
        files scanned, indexed, and skipped.
    """
    start = time.monotonic()
    stats = await indexer.update_index()
    elapsed = (time.monotonic() - start) * 1000

    return BenchmarkResult(
        name="incremental_index_update",
        iterations=1,
        total_ms=round(elapsed, 2),
        avg_ms=round(elapsed, 2),
        min_ms=round(elapsed, 2),
        max_ms=round(elapsed, 2),
        details={
            "files_scanned": stats.files_scanned,
            "files_indexed": stats.files_indexed,
            "files_skipped": stats.files_skipped,
        },
    )
