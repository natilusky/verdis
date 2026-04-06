# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false
"""Reciprocal Rank Fusion (RRF) for combining search results.

Merges BM25 and vector search rankings using the RRF formula:
    score(d) = sum( 1 / (k + rank_i(d)) )  for each ranking i

This produces a unified ranking that balances keyword and semantic
relevance without requiring score normalization.
"""

from __future__ import annotations

import structlog

from verdis.search.models import SearchResult

logger = structlog.get_logger(__name__)

# Default RRF constant — controls how much rank position matters.
# Higher k reduces the influence of high ranks.
DEFAULT_RRF_K: int = 60


class RRFFusion:
    """Reciprocal Rank Fusion combiner.

    Merges two ranked lists (typically BM25 and vector search)
    into a single fused ranking.

    Args:
        k: RRF constant (default 60). Higher values make ranking
           less sensitive to position differences.
        bm25_weight: Weight multiplier for BM25 RRF scores (default 1.0).
        vector_weight: Weight multiplier for vector RRF scores (default 1.0).
    """

    def __init__(
        self,
        k: int = DEFAULT_RRF_K,
        bm25_weight: float = 1.0,
        vector_weight: float = 1.0,
    ) -> None:
        if k < 1:
            msg = f"k must be >= 1, got {k}"
            raise ValueError(msg)
        self._k = k
        self._bm25_weight = bm25_weight
        self._vector_weight = vector_weight

    @property
    def k(self) -> int:
        """Return the RRF constant."""
        return self._k

    @property
    def bm25_weight(self) -> float:
        """Return the BM25 weight."""
        return self._bm25_weight

    @property
    def vector_weight(self) -> float:
        """Return the vector weight."""
        return self._vector_weight

    def fuse(
        self,
        bm25_results: list[SearchResult],
        vector_results: list[SearchResult],
        limit: int = 10,
    ) -> list[SearchResult]:
        """Fuse two ranked lists using RRF.

        For each document, the RRF score is computed as:
            score = bm25_weight / (k + bm25_rank) + vector_weight / (k + vector_rank)

        Documents appearing in only one list are assigned a penalty
        rank of len(other_list) + 1.

        Args:
            bm25_results: BM25 search results (ranked by score).
            vector_results: Vector search results (ranked by score).
            limit: Maximum results to return.

        Returns:
            Fused results ranked by combined RRF score.

        Note:
            RRF computation is O(n log n) and runs synchronously.
            This is appropriate for current scale (typical result sets < 100 items).
            If result volumes grow significantly, consider async implementation.
        """
        # Build chunk_id → result mapping and rank maps
        chunk_data: dict[str, SearchResult] = {}
        bm25_ranks: dict[str, int] = {}
        vector_ranks: dict[str, int] = {}

        for rank, result in enumerate(bm25_results, start=1):
            cid = result.chunk_id or f"{result.file_path}:{result.start_line}"
            bm25_ranks[cid] = rank
            chunk_data[cid] = result

        for rank, result in enumerate(vector_results, start=1):
            cid = result.chunk_id or f"{result.file_path}:{result.start_line}"
            vector_ranks[cid] = rank
            if cid not in chunk_data:
                chunk_data[cid] = result

        # Compute RRF scores
        all_chunk_ids = set(bm25_ranks.keys()) | set(vector_ranks.keys())
        bm25_penalty = len(bm25_results) + 1
        vector_penalty = len(vector_results) + 1

        scored: list[tuple[str, float]] = []
        for cid in all_chunk_ids:
            bm25_rank = bm25_ranks.get(cid, bm25_penalty)
            vec_rank = vector_ranks.get(cid, vector_penalty)

            rrf_score = self._bm25_weight / (self._k + bm25_rank) + self._vector_weight / (
                self._k + vec_rank
            )
            scored.append((cid, rrf_score))

        # Sort by score descending
        scored.sort(key=lambda x: x[1], reverse=True)

        # Build fused results
        fused: list[SearchResult] = []
        for cid, score in scored[:limit]:
            original = chunk_data[cid]
            fused.append(
                SearchResult(
                    file_path=original.file_path,
                    start_line=original.start_line,
                    end_line=original.end_line,
                    content=original.content,
                    score=score,
                    source="fused",
                    chunk_id=cid,
                )
            )

        logger.info(
            "rrf_fusion",
            bm25_count=len(bm25_results),
            vector_count=len(vector_results),
            fused_count=len(fused),
            k=self._k,
        )

        return fused
