"""Shared data models for the search pipeline."""

from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True, slots=True)
class SearchResult:
    """A single search result from BM25, vector, or fused search.

    Attributes:
        file_path: Relative path to the source file.
        start_line: 1-based start line.
        end_line: 1-based end line (inclusive).
        content: The matched source code text.
        score: Relevance score (higher is better).
        source: Origin — "bm25", "vector", or "fused".
        chunk_id: Unique chunk identifier for deduplication in fusion.
    """

    file_path: str
    start_line: int
    end_line: int
    content: str
    score: float
    source: str
    chunk_id: str = ""
