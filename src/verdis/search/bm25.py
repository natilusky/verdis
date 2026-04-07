# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false, reportUnknownVariableType=false
# ruff: noqa: S608
"""BM25 full-text search using SQLite FTS5.

Provides keyword-based code search with Porter stemming,
boolean query support, and BM25 ranking.
"""

from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import text

from verdis.search.models import SearchResult

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from verdis.search.chunking import Chunk

logger = structlog.get_logger(__name__)

__all__ = ["BM25Search"]

# FTS5 table name
FTS_TABLE: str = "code_fts"

# Maximum query length to prevent excessive processing
MAX_QUERY_LENGTH: int = 1000


class BM25Search:
    """Full-text search engine backed by SQLite FTS5.

    Uses Porter stemming for better token matching (e.g., "running"
    matches "run") and FTS5's built-in BM25 ranking.

    Args:
        session_factory: SQLAlchemy async session factory.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create_table(self) -> None:
        """Create the FTS5 virtual table if it does not exist."""
        async with self._session_factory() as session:
            await session.execute(
                text(f"""
                CREATE VIRTUAL TABLE IF NOT EXISTS {FTS_TABLE} USING fts5(
                    chunk_id,
                    content,
                    file_path,
                    language,
                    chunk_type,
                    start_line UNINDEXED,
                    end_line UNINDEXED,
                    tokenize = 'porter'
                )
            """)
            )
            await session.commit()

    async def index(self, chunks: list[Chunk]) -> int:
        """Index a list of chunks into the FTS5 table.

        Clears existing data and re-inserts all chunks.

        Args:
            chunks: Code chunks to index.

        Returns:
            Number of chunks indexed.
        """
        if not chunks:
            return 0

        start = time.monotonic()
        async with self._session_factory() as session:
            # Clear existing FTS data
            await session.execute(text(f"DELETE FROM {FTS_TABLE}"))  # noqa: S608

            # Insert chunks in batches
            for chunk in chunks:
                chunk_id = f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}"
                await session.execute(
                    text(f"""
                        INSERT INTO {FTS_TABLE}
                            (chunk_id, content, file_path, language,
                             chunk_type, start_line, end_line)
                        VALUES (:chunk_id, :content, :file_path, :language,
                                :chunk_type, :start_line, :end_line)
                    """),
                    {
                        "chunk_id": chunk_id,
                        "content": chunk.content,
                        "file_path": chunk.file_path,
                        "language": chunk.language,
                        "chunk_type": chunk.chunk_type,
                        "start_line": chunk.start_line,
                        "end_line": chunk.end_line,
                    },
                )
            await session.commit()

        elapsed = time.monotonic() - start
        logger.info(
            "bm25_index_complete",
            chunks_indexed=len(chunks),
            latency_ms=round(elapsed * 1000, 1),
        )
        return len(chunks)

    async def index_incremental(self, chunks: list[Chunk]) -> int:
        """Add chunks without clearing existing data.

        First removes any existing entries for files present in the
        new chunks list, then inserts the new chunks. Uses batched
        deletions for performance.

        Args:
            chunks: New or updated chunks.

        Returns:
            Number of chunks indexed.
        """
        if not chunks:
            return 0

        # Gather unique file paths to update
        file_paths = list({c.file_path for c in chunks})

        async with self._session_factory() as session:
            # Batch delete: single query for all file paths (PERF-04)
            if file_paths:
                placeholders = ", ".join(f":fp_{i}" for i in range(len(file_paths)))
                params = {f"fp_{i}": fp for i, fp in enumerate(file_paths)}
                await session.execute(
                    text(f"DELETE FROM {FTS_TABLE} WHERE file_path IN ({placeholders})"),
                    params,
                )

            for chunk in chunks:
                chunk_id = f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}"
                await session.execute(
                    text(f"""
                        INSERT INTO {FTS_TABLE}
                            (chunk_id, content, file_path, language,
                             chunk_type, start_line, end_line)
                        VALUES (:chunk_id, :content, :file_path, :language,
                                :chunk_type, :start_line, :end_line)
                    """),
                    {
                        "chunk_id": chunk_id,
                        "content": chunk.content,
                        "file_path": chunk.file_path,
                        "language": chunk.language,
                        "chunk_type": chunk.chunk_type,
                        "start_line": chunk.start_line,
                        "end_line": chunk.end_line,
                    },
                )
            await session.commit()

        return len(chunks)

    async def remove_files(self, file_paths: list[str]) -> int:
        """Remove all FTS entries for the given file paths.

        Uses batched deletion for performance (PERF-04).

        Args:
            file_paths: Paths to remove.

        Returns:
            Number of file paths processed.
        """
        if not file_paths:
            return 0

        async with self._session_factory() as session:
            # Batch delete: single query for all file paths
            placeholders = ", ".join(f":fp_{i}" for i in range(len(file_paths)))
            params = {f"fp_{i}": fp for i, fp in enumerate(file_paths)}
            await session.execute(
                text(f"DELETE FROM {FTS_TABLE} WHERE file_path IN ({placeholders})"),
                params,
            )
            await session.commit()
        return len(file_paths)

    async def search(
        self,
        query: str,
        limit: int = 10,
    ) -> list[SearchResult]:
        """Search indexed code using FTS5 with BM25 ranking.

        Supports boolean queries: "security AND authentication",
        "vulnerability OR bug". Validates query length and normalizes
        scores to [0, 1] range (PERF-10).

        Args:
            query: Search query string.
            limit: Maximum number of results.

        Returns:
            List of SearchResult objects ranked by BM25 score.
        """
        if not query.strip():
            return []

        # SEC-004: Validate query length
        if len(query) > MAX_QUERY_LENGTH:
            logger.warning(
                "search_query_too_long",
                query_length=len(query),
                max_length=MAX_QUERY_LENGTH,
            )
            return []

        start = time.monotonic()
        # Sanitize query: escape special FTS5 characters
        safe_query = self._sanitize_query(query)

        async with self._session_factory() as session:
            result = await session.execute(
                text(f"""
                    SELECT chunk_id, content, file_path,
                           start_line, end_line, rank
                    FROM {FTS_TABLE}
                    WHERE {FTS_TABLE} MATCH :query
                    ORDER BY rank
                    LIMIT :limit
                """),
                {"query": safe_query, "limit": limit},
            )
            rows = result.fetchall()

        elapsed = time.monotonic() - start
        logger.info(
            "bm25_search",
            query=query,
            results=len(rows),
            latency_ms=round(elapsed * 1000, 1),
        )

        # Collect raw scores for normalization (PERF-10)
        results = []
        raw_scores = []
        for row in rows:
            # FTS5 rank is negative (more negative = better match)
            raw_score = -float(row[5]) if row[5] else 0.0
            raw_scores.append(raw_score)
            results.append((row, raw_score))

        # Min-max normalization to [0, 1] range (PERF-10)
        normalized_results = []
        if raw_scores:
            min_score = min(raw_scores)
            max_score = max(raw_scores)
            score_range = max_score - min_score

            for row, raw_score in results:
                # If all scores are equal, assign 1.0 to all
                # Otherwise normalize to [0, 1] with best scores near 1.0
                if score_range == 0:
                    normalized_score = 1.0
                else:
                    normalized_score = (raw_score - min_score) / score_range

                normalized_results.append(
                    SearchResult(
                        file_path=row[2],
                        start_line=int(row[3]),
                        end_line=int(row[4]),
                        content=row[1],
                        score=normalized_score,
                        source="bm25",
                        chunk_id=row[0],
                    )
                )

        return normalized_results

    @staticmethod
    def _sanitize_query(query: str) -> str:
        """Sanitize a query string for FTS5 MATCH syntax.

        SEC-001: Prevents FTS5 injection by:
        - Removing column filters (e.g., chunk_id:, file_path:)
        - Removing dangerous FTS5 operators (NEAR, *)
        - Preserving safe boolean operators (AND, OR, NOT)
        - Removing parentheses, brackets, and special chars
        - Handling tokens safely without removing underscores

        Args:
            query: Raw query string.

        Returns:
            Sanitized query safe for FTS5 MATCH.
        """
        # Remove column filter syntax (e.g., "chunk_id:", "file_path:")
        # Match word followed by colon at start or after whitespace
        sanitized = re.sub(r"(\s|^)\w+:", r"\1", query)

        # Remove dangerous FTS5 operators and syntax
        # NEAR, *, parentheses, brackets, braces, etc.
        sanitized = re.sub(r"\bNEAR\b", "", sanitized, flags=re.IGNORECASE)
        sanitized = re.sub(r"[()[\]{}<>*;]", "", sanitized)

        # Remove all non-alphanumeric except spaces, hyphens, underscores,
        # and word boundaries (which we need for AND/OR/NOT)
        sanitized = re.sub(r"[^a-zA-Z0-9\s\-_]", "", sanitized)

        # Split into tokens
        tokens = sanitized.split()
        if not tokens:
            return '""'  # Empty query returns no results

        # Preserve boolean operators, filter out isolated characters
        safe_ops = {"AND", "OR", "NOT"}
        result_tokens = []
        for token in tokens:
            if token.upper() in safe_ops:
                result_tokens.append(token.upper())
            elif len(token) > 0:
                # Wrap non-operator tokens in quotes for literal matching
                result_tokens.append(f'"{token}"')

        return " ".join(result_tokens) if result_tokens else '""'
