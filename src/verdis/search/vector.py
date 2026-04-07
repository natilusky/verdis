# pyright: reportOptionalMemberAccess=false, reportUnusedFunction=false, reportMissingTypeStubs=false, reportUnknownMemberType=false, reportAttributeAccessIssue=false, reportUnknownVariableType=false
# ruff: noqa: S608
"""Vector similarity search using sqlite-vec.

Provides cosine-similarity search over code embeddings stored
in a sqlite-vec virtual table. Pairs with EmbeddingService
for query embedding.
"""

from __future__ import annotations

import struct
import time
from typing import TYPE_CHECKING

import structlog

from verdis.search.embeddings import EMBEDDING_DIMENSION
from verdis.search.models import SearchResult

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from verdis.search.chunking import Chunk
    from verdis.search.embeddings import EmbeddingService

logger = structlog.get_logger(__name__)

# Table names
VEC_TABLE: str = "code_vectors"
VEC_META_TABLE: str = "code_vectors_meta"

# Constants for validation
MAX_QUERY_LENGTH: int = 1000
MAX_CONTENT_LENGTH: int = 50000
BYTES_PER_FLOAT32: int = 4


# Cache struct.Struct objects for common dimensions (PERF-09)
_STRUCT_CACHE: dict[int, struct.Struct] = {}


def _get_struct(dim: int) -> struct.Struct:
    """Get or create cached Struct object for packing/unpacking.

    Args:
        dim: Vector dimension.

    Returns:
        Cached struct.Struct object for the given dimension.
    """
    if dim not in _STRUCT_CACHE:
        _STRUCT_CACHE[dim] = struct.Struct(f"{dim}f")
    return _STRUCT_CACHE[dim]


def _vector_to_blob(vector: list[float]) -> bytes:
    """Pack a float vector into a binary blob for sqlite-vec.

    Args:
        vector: List of float values.

    Returns:
        Little-endian packed float32 bytes.
    """
    return _get_struct(len(vector)).pack(*vector)


def _blob_to_vector(blob: bytes, dim: int) -> list[float]:
    """Unpack a binary blob back into a float vector.

    Args:
        blob: Little-endian packed float32 bytes.
        dim: Expected vector dimension.

    Returns:
        List of float values.

    Raises:
        ValueError: If blob length does not match expected size.
    """
    expected_size = dim * BYTES_PER_FLOAT32
    if len(blob) != expected_size:
        msg = (
            f"blob size ({len(blob)}) does not match expected size ({expected_size}) for dim={dim}"
        )
        raise ValueError(msg)
    return list(_get_struct(dim).unpack(blob))


class VectorSearch:
    """Cosine similarity search over code embeddings.

    Uses sqlite-vec for efficient nearest-neighbor search with
    cosine distance metric. Metadata (file_path, line numbers,
    content) is stored in a companion table.

    Args:
        session_factory: SQLAlchemy async session factory.
        embedding_service: Service for generating query embeddings.
        dimension: Embedding vector dimension (default: 768).
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        embedding_service: EmbeddingService,
        dimension: int = EMBEDDING_DIMENSION,
    ) -> None:
        self._session_factory = session_factory
        self._embedding_service = embedding_service
        self._dimension = dimension
        self._extension_loaded: dict[int, bool] = {}
        self._extension_path: str | None = None
        self._extension_error: str | None = None

    async def _ensure_extension(self, aio_conn: object) -> bool:
        """Load sqlite-vec extension on the given connection (ARCH-02).

        Tracks whether the extension was already loaded on this
        connection object to avoid redundant loads. Gracefully handles
        extension loading failures (ARCH-11).

        Args:
            aio_conn: aiosqlite connection object.

        Returns:
            True if extension is available; False if unavailable.
        """
        conn_id = id(aio_conn)
        if conn_id in self._extension_loaded:
            return self._extension_loaded[conn_id]

        if self._extension_error:
            logger.warning(
                "sqlite_vec_unavailable",
                reason=self._extension_error,
            )
            return False

        try:
            if self._extension_path is None:
                import sqlite_vec

                self._extension_path = sqlite_vec.loadable_path()

            await aio_conn.enable_load_extension(True)
            await aio_conn.load_extension(self._extension_path)
            self._extension_loaded[conn_id] = True
            logger.debug("sqlite_vec_loaded", conn_id=conn_id)
            return True
        except Exception as e:
            self._extension_error = str(e)
            logger.warning(
                "sqlite_vec_load_failed",
                error=str(e),
            )
            return False

    async def create_tables(self) -> None:
        """Create the vector table and metadata table.

        Uses raw connection to load sqlite-vec extension and create
        the vec0 virtual table with cosine distance.

        Raises:
            RuntimeError: If sqlite-vec extension fails to load.
        """
        async with self._session_factory() as session:
            conn = await session.connection()
            raw = await conn.get_raw_connection()
            # aiosqlite wraps a sqlite3 connection
            aio_conn = raw.driver_connection

            if not await self._ensure_extension(aio_conn):
                msg = "sqlite-vec extension failed to load"
                raise RuntimeError(msg)

            # Create vec0 virtual table with cosine distance
            await aio_conn.execute(f"""
                CREATE VIRTUAL TABLE IF NOT EXISTS {VEC_TABLE}
                USING vec0(
                    chunk_id TEXT PRIMARY KEY,
                    embedding float[{self._dimension}] distance_metric=cosine
                )
            """)

            # Create metadata table for chunk content
            await aio_conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {VEC_META_TABLE} (
                    chunk_id TEXT PRIMARY KEY,
                    file_path TEXT NOT NULL,
                    start_line INTEGER NOT NULL,
                    end_line INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    chunk_type TEXT NOT NULL,
                    language TEXT NOT NULL
                )
            """)
            await aio_conn.commit()

    async def index(self, chunks: list[Chunk], embeddings: list[list[float]]) -> int:
        """Index chunks with pre-computed embeddings.

        Clears existing data and inserts all chunks.

        Args:
            chunks: Code chunks to index.
            embeddings: Pre-computed embedding vectors (same order as chunks).

        Returns:
            Number of chunks indexed.

        Raises:
            ValueError: If chunks and embeddings lists have different lengths.
        """
        if len(chunks) != len(embeddings):
            msg = f"chunks ({len(chunks)}) and embeddings ({len(embeddings)}) must be same length"
            raise ValueError(msg)

        if not chunks:
            return 0

        start = time.monotonic()
        async with self._session_factory() as session:
            conn = await session.connection()
            raw = await conn.get_raw_connection()
            aio_conn = raw.driver_connection

            if not await self._ensure_extension(aio_conn):
                logger.warning("vector_index_skipped_no_extension")
                return 0

            # Clear existing data
            await aio_conn.execute(f"DELETE FROM {VEC_TABLE}")
            await aio_conn.execute(f"DELETE FROM {VEC_META_TABLE}")

            for chunk, embedding in zip(chunks, embeddings, strict=True):
                chunk_id = f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}"
                blob = _vector_to_blob(embedding)
                # Truncate content for storage (SEC-011)
                content = chunk.content[:MAX_CONTENT_LENGTH]

                await aio_conn.execute(
                    f"INSERT INTO {VEC_TABLE}(chunk_id, embedding) VALUES (?, ?)",
                    [chunk_id, blob],
                )
                await aio_conn.execute(
                    f"""INSERT INTO {VEC_META_TABLE}
                        (chunk_id, file_path, start_line, end_line,
                         content, chunk_type, language)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    [
                        chunk_id,
                        chunk.file_path,
                        chunk.start_line,
                        chunk.end_line,
                        content,
                        chunk.chunk_type,
                        chunk.language,
                    ],
                )

            await aio_conn.commit()

        elapsed = time.monotonic() - start
        logger.info(
            "vector_index_complete",
            chunks_indexed=len(chunks),
            latency_ms=round(elapsed * 1000, 1),
        )
        return len(chunks)

    async def index_incremental(
        self,
        chunks: list[Chunk],
        embeddings: list[list[float]],
    ) -> int:
        """Incrementally update the vector index.

        Removes existing entries for files in the chunks list,
        then inserts the new data. Uses batched deletes to avoid N+1.

        Args:
            chunks: New or updated chunks.
            embeddings: Corresponding embeddings.

        Returns:
            Number of chunks indexed.
        """
        if len(chunks) != len(embeddings):
            msg = f"chunks ({len(chunks)}) and embeddings ({len(embeddings)}) must be same length"
            raise ValueError(msg)

        if not chunks:
            return 0

        file_paths = {c.file_path for c in chunks}

        async with self._session_factory() as session:
            conn = await session.connection()
            raw = await conn.get_raw_connection()
            aio_conn = raw.driver_connection

            if not await self._ensure_extension(aio_conn):
                logger.warning("vector_index_incremental_skipped_no_extension")
                return 0

            # Batch delete old entries for these files (PERF-03)
            # First collect old chunk_ids before deleting from meta table
            file_paths_list = list(file_paths)
            cursor = await aio_conn.execute(
                f"""SELECT chunk_id FROM {VEC_META_TABLE}
                   WHERE file_path IN ({",".join("?" * len(file_paths_list))})""",
                file_paths_list,
            )
            old_ids = [row[0] for row in await cursor.fetchall()]

            # Delete from both tables
            placeholders = ",".join("?" * len(file_paths_list))
            await aio_conn.execute(
                f"DELETE FROM {VEC_META_TABLE} WHERE file_path IN ({placeholders})",
                file_paths_list,
            )

            if old_ids:
                chunk_placeholders = ",".join("?" * len(old_ids))
                await aio_conn.execute(
                    f"DELETE FROM {VEC_TABLE} WHERE chunk_id IN ({chunk_placeholders})",
                    old_ids,
                )

            # Insert new entries
            for chunk, embedding in zip(chunks, embeddings, strict=True):
                chunk_id = f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}"
                blob = _vector_to_blob(embedding)
                # Truncate content for storage (SEC-011)
                content = chunk.content[:MAX_CONTENT_LENGTH]

                await aio_conn.execute(
                    f"INSERT INTO {VEC_TABLE}(chunk_id, embedding) VALUES (?, ?)",
                    [chunk_id, blob],
                )
                await aio_conn.execute(
                    f"""INSERT INTO {VEC_META_TABLE}
                        (chunk_id, file_path, start_line, end_line,
                         content, chunk_type, language)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    [
                        chunk_id,
                        chunk.file_path,
                        chunk.start_line,
                        chunk.end_line,
                        content,
                        chunk.chunk_type,
                        chunk.language,
                    ],
                )

            await aio_conn.commit()

        return len(chunks)

    async def remove_files(self, file_paths: list[str]) -> int:
        """Remove all vector entries for the given file paths.

        Uses batched deletes to avoid N+1 queries.

        Args:
            file_paths: Paths to remove.

        Returns:
            Number of file paths processed.
        """
        if not file_paths:
            return 0

        async with self._session_factory() as session:
            conn = await session.connection()
            raw = await conn.get_raw_connection()
            aio_conn = raw.driver_connection

            if not await self._ensure_extension(aio_conn):
                logger.warning("vector_remove_files_skipped_no_extension")
                return len(file_paths)

            # Batch delete meta entries (PERF-03)
            placeholders = ",".join("?" * len(file_paths))
            await aio_conn.execute(
                f"DELETE FROM {VEC_META_TABLE} WHERE file_path IN ({placeholders})",
                file_paths,
            )

            # Batch delete vec entries by collecting chunk_ids first
            cursor = await aio_conn.execute(
                f"""SELECT chunk_id FROM {VEC_META_TABLE}
                   WHERE file_path IN ({",".join("?" * len(file_paths))})""",
                file_paths,
            )
            old_ids = [row[0] for row in await cursor.fetchall()]
            if old_ids:
                chunk_placeholders = ",".join("?" * len(old_ids))
                await aio_conn.execute(
                    f"DELETE FROM {VEC_TABLE} WHERE chunk_id IN ({chunk_placeholders})",
                    old_ids,
                )

            await aio_conn.commit()

        return len(file_paths)

    async def search(
        self,
        query: str,
        k: int = 10,
    ) -> list[SearchResult]:
        """Search for code similar to the query using cosine similarity.

        Args:
            query: Natural language or code query.
            k: Number of nearest neighbors to return.

        Returns:
            List of SearchResult objects ranked by similarity.

        Raises:
            ValueError: If query exceeds MAX_QUERY_LENGTH.
        """
        if not query.strip():
            return []

        # Validate query length (SEC-004)
        if len(query) > MAX_QUERY_LENGTH:
            msg = f"query length ({len(query)}) exceeds maximum ({MAX_QUERY_LENGTH})"
            raise ValueError(msg)

        start = time.monotonic()

        # Embed the query
        query_vector = await self._embedding_service.embed(query)
        query_blob = _vector_to_blob(query_vector)

        embed_time = time.monotonic() - start
        search_start = time.monotonic()

        async with self._session_factory() as session:
            conn = await session.connection()
            raw = await conn.get_raw_connection()
            aio_conn = raw.driver_connection

            if not await self._ensure_extension(aio_conn):
                logger.warning("vector_search_skipped_no_extension")
                return []

            # KNN search with cosine distance
            cursor = await aio_conn.execute(
                f"""
                SELECT v.chunk_id, v.distance,
                       m.file_path, m.start_line, m.end_line, m.content
                FROM {VEC_TABLE} v
                JOIN {VEC_META_TABLE} m ON v.chunk_id = m.chunk_id
                WHERE v.embedding MATCH ? AND k = ?
                ORDER BY v.distance
                """,
                [query_blob, k],
            )
            rows = await cursor.fetchall()

        search_time = time.monotonic() - search_start
        total_time = time.monotonic() - start

        logger.info(
            "vector_search",
            query_preview=query[:50],
            results=len(rows),
            embed_ms=round(embed_time * 1000, 1),
            search_ms=round(search_time * 1000, 1),
            total_ms=round(total_time * 1000, 1),
        )

        results = []
        for row in rows:
            # Cosine distance: 0 = identical, 2 = opposite
            # Convert to similarity score: 1 - distance
            # Distance may be None for zero-magnitude vectors
            raw_distance = row[1]
            distance = float(raw_distance) if raw_distance is not None else 1.0
            similarity = max(0.0, 1.0 - distance)

            results.append(
                SearchResult(
                    file_path=row[2],
                    start_line=int(row[3]),
                    end_line=int(row[4]),
                    content=row[5],
                    score=similarity,
                    source="vector",
                    chunk_id=row[0],
                )
            )

        return results
