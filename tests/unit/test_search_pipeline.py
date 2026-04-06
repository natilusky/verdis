"""Tests for search pipeline orchestration."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from verdis.search.fusion import RRFFusion
from verdis.search.models import SearchResult
from verdis.search.pipeline import SearchPipeline


def _result(chunk_id: str, score: float, source: str) -> SearchResult:
    return SearchResult(
        file_path="test.py",
        start_line=1,
        end_line=10,
        content=f"content for {chunk_id}",
        score=score,
        source=source,
        chunk_id=chunk_id,
    )


def _mock_bm25(results: list[SearchResult] | None = None) -> MagicMock:
    mock = MagicMock()
    mock.search = AsyncMock(return_value=results or [])
    return mock


def _mock_vector(results: list[SearchResult] | None = None) -> MagicMock:
    mock = MagicMock()
    mock.search = AsyncMock(return_value=results or [])
    return mock


class TestSearchPipeline:
    """Test hybrid search pipeline."""

    @pytest.mark.asyncio
    async def test_fused_search(self):
        bm25 = _mock_bm25([_result("A", 5.0, "bm25"), _result("B", 3.0, "bm25")])
        vector = _mock_vector([_result("B", 0.9, "vector"), _result("C", 0.7, "vector")])
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search("test query", limit=5)
        assert len(results) >= 1
        assert all(r.source == "fused" for r in results)

    @pytest.mark.asyncio
    async def test_parallel_execution(self):
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        vector = _mock_vector([_result("B", 0.9, "vector")])
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search("query", parallel=True)
        assert len(results) >= 1
        bm25.search.assert_awaited_once()
        vector.search.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_sequential_execution(self):
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        vector = _mock_vector([_result("B", 0.9, "vector")])
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search("query", parallel=False)
        assert len(results) >= 1

    @pytest.mark.asyncio
    async def test_empty_query(self):
        bm25 = _mock_bm25()
        vector = _mock_vector()
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search("")
        assert results == []

    @pytest.mark.asyncio
    async def test_no_results(self):
        bm25 = _mock_bm25([])
        vector = _mock_vector([])
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search("nothing matches")
        assert results == []

    @pytest.mark.asyncio
    async def test_custom_fusion_weights(self):
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        vector = _mock_vector([_result("B", 0.9, "vector")])
        fusion = RRFFusion(k=60, bm25_weight=2.0, vector_weight=1.0)
        pipeline = SearchPipeline(bm25, vector, fusion=fusion)

        results = await pipeline.search("query")
        # A should rank higher due to BM25 weight boost
        assert results[0].chunk_id == "A"

    @pytest.mark.asyncio
    async def test_bm25_only(self):
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        vector = _mock_vector()
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search_bm25_only("query")
        assert len(results) == 1
        assert results[0].source == "bm25"

    @pytest.mark.asyncio
    async def test_vector_only(self):
        bm25 = _mock_bm25()
        vector = _mock_vector([_result("B", 0.9, "vector")])
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search_vector_only("query")
        assert len(results) == 1
        assert results[0].source == "vector"

    @pytest.mark.asyncio
    async def test_limit_applied(self):
        bm25_results = [_result(f"b{i}", float(10 - i), "bm25") for i in range(10)]
        vec_results = [_result(f"v{i}", float(10 - i) / 10, "vector") for i in range(10)]
        bm25 = _mock_bm25(bm25_results)
        vector = _mock_vector(vec_results)
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search("query", limit=3)
        assert len(results) <= 3

    @pytest.mark.asyncio
    async def test_error_propagation_bm25_fails_vector_succeeds(self):
        """TEST-14 (LOW): Test error propagation when one backend fails.
        When BM25 raises exception but vector succeeds in parallel mode,
        verify results are returned from vector.
        """
        vector = _mock_vector([_result("C", 0.8, "vector")])
        bm25 = _mock_bm25()
        bm25.search = AsyncMock(side_effect=RuntimeError("BM25 failed"))
        pipeline = SearchPipeline(bm25, vector)

        # With parallel=True and one backend failing, should return results
        # from the working backend (vector). Source becomes 'fused' after RRF.
        results = await pipeline.search("query", parallel=True)
        assert len(results) > 0
        # Results come from vector search, even though marked as 'fused'
        assert results[0].chunk_id == "C"

    @pytest.mark.asyncio
    async def test_error_propagation_one_backend_empty(self):
        """TEST-14 (LOW): Test error handling when one backend returns empty.
        BM25 returns results but vector returns empty (no exception).
        Verify results from BM25 are still returned.
        """
        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        vector = _mock_vector([])  # Empty but no exception
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search("query", parallel=True)
        assert len(results) > 0

    @pytest.mark.asyncio
    async def test_fused_results_score_order(self):
        """TEST-24 (LOW): Verify fused results are in score-descending order."""
        bm25 = _mock_bm25([_result("A", 10.0, "bm25"), _result("B", 5.0, "bm25")])
        vector = _mock_vector([_result("B", 0.9, "vector"), _result("C", 0.7, "vector")])
        pipeline = SearchPipeline(bm25, vector)

        results = await pipeline.search("test query", limit=10)
        # Results should be sorted by score in descending order
        for i in range(len(results) - 1):
            assert results[i].score >= results[i + 1].score

    @pytest.mark.asyncio
    async def test_concurrent_search_operations(self):
        """TEST-03 (MEDIUM): Run multiple pipeline.search() calls concurrently.
        Verify all return valid results without interference.
        """
        import asyncio as _asyncio

        bm25 = _mock_bm25([_result("A", 5.0, "bm25")])
        vector = _mock_vector([_result("B", 0.9, "vector")])
        pipeline = SearchPipeline(bm25, vector)

        # Run multiple searches concurrently
        queries = ["query1", "query2", "query3"]
        results_list = await _asyncio.gather(
            *[pipeline.search(q) for q in queries]
        )

        # All should complete successfully
        assert len(results_list) == 3
        for results in results_list:
            assert isinstance(results, list)
