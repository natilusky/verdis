"""Search pipeline orchestrating BM25 + vector search with RRF fusion.

Runs keyword and semantic search in parallel, then fuses results
using Reciprocal Rank Fusion for a unified ranking.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

import structlog

from verdis.search.fusion import RRFFusion

if TYPE_CHECKING:
    from verdis.search.bm25 import BM25Search
    from verdis.search.models import SearchResult
    from verdis.search.vector import VectorSearch

logger = structlog.get_logger(__name__)


class SearchPipeline:
    """Orchestrate hybrid search: BM25 + vector → RRF fusion.

    Runs BM25 (keyword) and vector (semantic) search either in
    parallel or sequentially, then fuses results with RRF.

    Args:
        bm25_search: BM25 search backend.
        vector_search: Vector search backend.
        fusion: RRF fusion instance (uses defaults if not provided).
    """

    def __init__(
        self,
        bm25_search: BM25Search,
        vector_search: VectorSearch,
        fusion: RRFFusion | None = None,
    ) -> None:
        self._bm25 = bm25_search
        self._vector = vector_search
        self._fusion = fusion or RRFFusion()

    async def search(
        self,
        query: str,
        limit: int = 10,
        *,
        parallel: bool = True,
        bm25_limit: int = 20,
        vector_k: int = 20,
    ) -> list[SearchResult]:
        """Execute hybrid search and return fused results.

        Args:
            query: Search query string.
            limit: Maximum results to return after fusion.
            parallel: If True, run BM25 and vector search concurrently.
            bm25_limit: How many BM25 results to retrieve before fusion.
            vector_k: How many vector results to retrieve before fusion.

        Returns:
            Fused search results ranked by combined relevance.
        """
        if not query.strip():
            return []

        start = time.monotonic()

        if parallel:
            results = await asyncio.gather(
                self._bm25.search(query, limit=bm25_limit),
                self._vector.search(query, k=vector_k),
                return_exceptions=True,
            )
            # Handle exceptions from parallel execution
            bm25_results = results[0] if not isinstance(results[0], Exception) else []
            vector_results = results[1] if not isinstance(results[1], Exception) else []

            if isinstance(results[0], Exception):
                logger.warning(
                    "bm25_search_failed",
                    error=str(results[0]),
                    query_preview=query[:50],
                )
            if isinstance(results[1], Exception):
                logger.warning(
                    "vector_search_failed",
                    error=str(results[1]),
                    query_preview=query[:50],
                )

            # Re-raise if both backends failed with exceptions
            if isinstance(results[0], Exception) and isinstance(
                results[1], Exception
            ):
                msg = (
                    f"Both BM25 and vector search failed for query: {query[:50]}"
                )
                raise RuntimeError(msg) from results[0]
        else:
            bm25_results = await self._bm25.search(query, limit=bm25_limit)
            vector_results = await self._vector.search(query, k=vector_k)

        bm25_time = time.monotonic() - start
        fusion_start = time.monotonic()

        fused = self._fusion.fuse(bm25_results, vector_results, limit=limit)

        fusion_time = time.monotonic() - fusion_start
        total_time = time.monotonic() - start

        logger.info(
            "search_pipeline",
            query_preview=query[:50],
            bm25_results=len(bm25_results),
            vector_results=len(vector_results),
            fused_results=len(fused),
            search_ms=round(bm25_time * 1000, 1),
            fusion_ms=round(fusion_time * 1000, 1),
            total_ms=round(total_time * 1000, 1),
            parallel=parallel,
        )

        return fused

    async def search_bm25_only(
        self,
        query: str,
        limit: int = 10,
    ) -> list[SearchResult]:
        """Run only BM25 keyword search (for debugging/benchmarking).

        Args:
            query: Search query.
            limit: Max results.

        Returns:
            BM25 search results.
        """
        return await self._bm25.search(query, limit=limit)

    async def search_vector_only(
        self,
        query: str,
        k: int = 10,
    ) -> list[SearchResult]:
        """Run only vector similarity search (for debugging/benchmarking).

        Args:
            query: Search query.
            k: Number of neighbors.

        Returns:
            Vector search results.
        """
        return await self._vector.search(query, k=k)
