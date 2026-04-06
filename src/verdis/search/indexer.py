"""Code indexer for building and updating search indices.

Coordinates chunking, embedding, and storage across BM25 and
vector search backends. Supports incremental indexing via
SHA-256 file hash change detection.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path  # noqa: TC003 — used at runtime in _scan_files, _hash_file
from typing import TYPE_CHECKING

import structlog

from verdis.search.chunking import (
    MAX_FILE_SIZE,
    ChunkerFactory,
    should_skip_path,
)

if TYPE_CHECKING:
    from verdis.search.bm25 import BM25Search
    from verdis.search.chunking import Chunk
    from verdis.search.embeddings import EmbeddingService
    from verdis.search.vector import VectorSearch

logger = structlog.get_logger(__name__)


@dataclass
class FileInfo:
    """File hash and modification time info for quick-reject optimization.

    Attributes:
        hash: SHA-256 hex digest of file content.
        mtime_ns: Modification time in nanoseconds since epoch.
    """

    hash: str
    mtime_ns: int


class IndexStats:
    """Statistics from an indexing operation.

    Attributes:
        files_scanned: Number of files scanned.
        files_indexed: Number of files actually indexed (new or changed).
        files_skipped: Number of files skipped (unchanged, too large, etc.).
        files_deleted: Number of files removed from index (deleted from disk).
        chunks_created: Total chunks created.
        embeddings_generated: Number of new embeddings generated.
        duration_seconds: Total indexing time.
    """

    def __init__(self) -> None:
        self.files_scanned: int = 0
        self.files_indexed: int = 0
        self.files_skipped: int = 0
        self.files_deleted: int = 0
        self.chunks_created: int = 0
        self.embeddings_generated: int = 0
        self.duration_seconds: float = 0.0


class CodeIndexer:
    """Builds and updates BM25 + vector search indices for a code project.

    Supports two modes:
        - Full build: scan all files, chunk, embed, and index from scratch.
        - Incremental update: detect changed files via SHA-256 hashes,
          only re-index modified or new files.

    Args:
        project_path: Root directory of the project to index.
        bm25_search: BM25 search backend.
        vector_search: Vector search backend.
        embedding_service: Service for generating embeddings.
        chunker_factory: Factory for selecting chunking strategy.
    """

    def __init__(
        self,
        project_path: Path,
        bm25_search: BM25Search,
        vector_search: VectorSearch,
        embedding_service: EmbeddingService,
        chunker_factory: ChunkerFactory | None = None,
    ) -> None:
        self._project_path = project_path.resolve()
        self._bm25 = bm25_search
        self._vector = vector_search
        self._embedding = embedding_service
        self._chunker = chunker_factory or ChunkerFactory()
        # Hash store: relative_path → FileInfo (hash + mtime_ns).
        # Persisted to .verdis-index-hashes.json in project root.
        self._file_hashes: dict[str, FileInfo] = {}
        self._hashes_file = self._project_path / ".verdis-index-hashes.json"
        # Load persisted hashes if available
        self.load_hashes(self._hashes_file)

    @property
    def file_hashes(self) -> dict[str, str]:
        """Return the current file hash map (relative path → sha256).

        Returns:
            Dictionary mapping relative paths to SHA-256 hex digests.
        """
        return {path: info.hash for path, info in self._file_hashes.items()}

    async def build_index(
        self,
        *,
        progress_callback: object | None = None,
    ) -> IndexStats:
        """Build the full search index from scratch.

        Scans all files, chunks them, generates embeddings, and
        populates both BM25 and vector indices.

        Args:
            progress_callback: Optional callable(stage, completed, total).

        Returns:
            IndexStats with details of the indexing operation.
        """
        start = time.monotonic()
        stats = IndexStats()

        # Phase 1: Scan and hash files
        file_map = self._scan_files()
        stats.files_scanned = len(file_map)

        if not file_map:
            logger.info("index_build_empty", path=str(self._project_path))
            return stats

        # Phase 2: Read and chunk files
        all_chunks: list[Chunk] = []
        for rel_path in file_map:
            abs_path = self._project_path / rel_path
            try:
                content = abs_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                logger.warning("file_read_failed", path=rel_path)
                stats.files_skipped += 1
                continue

            # Check if replacement character was inserted (encoding issues)
            if "\ufffd" in content:
                logger.debug(
                    "encoding_replacement_detected",
                    path=rel_path,
                    note="Invalid UTF-8 bytes replaced with U+FFFD",
                )

            chunks = self._chunker.chunk_file(content, rel_path)
            all_chunks.extend(chunks)
            stats.files_indexed += 1

        stats.chunks_created = len(all_chunks)

        if not all_chunks:
            logger.info("index_build_no_chunks", files=stats.files_scanned)
            return stats

        # Phase 3: Generate embeddings
        texts = [c.content for c in all_chunks]
        embeddings = await self._embedding.embed_batch(texts)
        stats.embeddings_generated = len(embeddings)

        # Phase 4: Index into BM25 and vector stores (with transactional safety)
        try:
            await self._bm25.index(all_chunks)
        except Exception as e:
            logger.error("bm25_index_failed", error=str(e))
            raise

        try:
            await self._vector.index(all_chunks, embeddings)
        except Exception as e:
            logger.warning(
                "vector_index_failed_after_bm25",
                error=str(e),
                note=("BM25 index updated but vector index failed; indices may be inconsistent"),
            )
            raise

        # Update hash map with mtime info from current files
        self._file_hashes = {}
        for path, hash_val in file_map.items():
            try:
                abs_path = self._project_path / path
                mtime_ns = abs_path.stat().st_mtime_ns
            except OSError:
                mtime_ns = 0
            self._file_hashes[path] = FileInfo(hash=hash_val, mtime_ns=mtime_ns)

        # Persist hashes to disk
        self.save_hashes(self._hashes_file)

        stats.duration_seconds = time.monotonic() - start
        logger.info(
            "index_build_complete",
            files_scanned=stats.files_scanned,
            files_indexed=stats.files_indexed,
            chunks=stats.chunks_created,
            embeddings=stats.embeddings_generated,
            duration_s=round(stats.duration_seconds, 2),
        )
        return stats

    async def update_index(
        self,
        *,
        progress_callback: object | None = None,
    ) -> IndexStats:
        """Incrementally update the index.

        Compares current file hashes against stored hashes to detect:
        - New files (not in stored hashes)
        - Modified files (hash changed)
        - Deleted files (in stored hashes but not on disk)

        Only re-chunks and re-embeds new/modified files.

        Args:
            progress_callback: Optional callable(stage, completed, total).

        Returns:
            IndexStats with details of the update.
        """
        start = time.monotonic()
        stats = IndexStats()

        # If no previous hashes, do a full build
        if not self._file_hashes:
            return await self.build_index(progress_callback=progress_callback)

        # Phase 1: Scan current files
        current_files = self._scan_files()
        stats.files_scanned = len(current_files)

        old_paths = set(self._file_hashes.keys())
        new_paths = set(current_files.keys())

        # Detect changes
        added = new_paths - old_paths
        deleted = old_paths - new_paths
        common = old_paths & new_paths
        modified = {p for p in common if current_files[p] != self._file_hashes[p].hash}
        unchanged = common - modified

        stats.files_skipped = len(unchanged)
        stats.files_deleted = len(deleted)

        to_index = added | modified

        logger.info(
            "index_update_diff",
            added=len(added),
            modified=len(modified),
            deleted=len(deleted),
            unchanged=len(unchanged),
        )

        # Phase 2: Remove deleted files from indices
        if deleted:
            deleted_list = list(deleted)
            await self._bm25.remove_files(deleted_list)
            await self._vector.remove_files(deleted_list)
            for p in deleted:
                self._file_hashes.pop(p, None)

        # Phase 3: Chunk and embed new/modified files
        if to_index:
            new_chunks: list[Chunk] = []
            for rel_path in to_index:
                abs_path = self._project_path / rel_path
                try:
                    content = abs_path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    logger.warning("file_read_failed", path=rel_path)
                    stats.files_skipped += 1
                    continue

                # Check if replacement character was inserted (encoding issues)
                if "\ufffd" in content:
                    logger.debug(
                        "encoding_replacement_detected",
                        path=rel_path,
                        note="Invalid UTF-8 bytes replaced with U+FFFD",
                    )

                chunks = self._chunker.chunk_file(content, rel_path)
                new_chunks.extend(chunks)
                stats.files_indexed += 1

            stats.chunks_created = len(new_chunks)

            if new_chunks:
                texts = [c.content for c in new_chunks]
                embeddings = await self._embedding.embed_batch(texts)
                stats.embeddings_generated = len(embeddings)

                # Index with transactional safety (known limitation: not atomic)
                try:
                    await self._bm25.index_incremental(new_chunks)
                except Exception as e:
                    logger.error("bm25_incremental_failed", error=str(e))
                    raise

                try:
                    await self._vector.index_incremental(new_chunks, embeddings)
                except Exception as e:
                    logger.warning(
                        "vector_incremental_failed_after_bm25",
                        error=str(e),
                        note=(
                            "BM25 index updated but vector index failed; "
                            "indices may be inconsistent"
                        ),
                    )
                    raise

            # Update hashes for indexed files with current mtime
            for p in to_index:
                if p in current_files:
                    try:
                        abs_path = self._project_path / p
                        mtime_ns = abs_path.stat().st_mtime_ns
                    except OSError:
                        mtime_ns = 0
                    self._file_hashes[p] = FileInfo(hash=current_files[p], mtime_ns=mtime_ns)

        stats.duration_seconds = time.monotonic() - start
        logger.info(
            "index_update_complete",
            files_indexed=stats.files_indexed,
            files_deleted=stats.files_deleted,
            chunks=stats.chunks_created,
            duration_s=round(stats.duration_seconds, 2),
        )

        # Persist updated hashes to disk
        self.save_hashes(self._hashes_file)

        return stats

    async def reindex_project(self) -> IndexStats:
        """Force a complete rebuild of all indices.

        Clears stored hashes and rebuilds from scratch.

        Returns:
            IndexStats from the rebuild.
        """
        self._file_hashes.clear()
        # save_hashes is called in build_index
        return await self.build_index()

    def _scan_files(self) -> dict[str, str]:
        """Scan the project directory and compute file hashes.

        Uses mtime as a quick-reject to avoid re-hashing unchanged files.
        Only computes SHA-256 for files with new or changed mtime.

        Returns:
            Mapping of relative file path → SHA-256 hex digest.
        """
        file_map: dict[str, str] = {}

        if not self._project_path.is_dir():
            logger.warning("project_path_not_dir", path=str(self._project_path))
            return file_map

        for abs_path in self._project_path.rglob("*"):
            if not abs_path.is_file():
                continue

            rel_path = abs_path.relative_to(self._project_path)
            rel_path_str = str(rel_path)

            # Skip Verdis internal files
            if abs_path.name == ".verdis-index-hashes.json":
                continue

            if should_skip_path(rel_path):
                continue

            # Skip files exceeding size limit
            try:
                stat_info = abs_path.stat()
                size = stat_info.st_size
            except OSError:
                continue

            if size > MAX_FILE_SIZE:
                logger.debug("file_too_large", path=str(rel_path), size=size)
                continue

            if size == 0:
                continue

            # Check file readability before hashing
            if not os.access(str(abs_path), os.R_OK):
                logger.debug("file_not_readable", path=rel_path_str)
                continue

            # Quick-reject: if mtime unchanged, skip hashing
            mtime_ns = stat_info.st_mtime_ns
            if rel_path_str in self._file_hashes:
                cached_info = self._file_hashes[rel_path_str]
                if cached_info.mtime_ns == mtime_ns:
                    file_map[rel_path_str] = cached_info.hash
                    continue

            # Compute SHA-256 hash only for changed/new files
            file_hash = self._hash_file(abs_path)
            file_map[rel_path_str] = file_hash

        return file_map

    @staticmethod
    def _hash_file(path: Path) -> str:
        """Compute SHA-256 hash of a file.

        Args:
            path: Absolute path to the file.

        Returns:
            Hex-encoded SHA-256 digest, or empty string on error.
        """
        sha = hashlib.sha256()
        try:
            with open(path, "rb") as f:
                for block in iter(lambda: f.read(8192), b""):
                    sha.update(block)
        except OSError:
            return ""
        return sha.hexdigest()

    def save_hashes(self, path: Path) -> None:
        """Persist file hashes to disk as JSON.

        Serializes the _file_hashes dict to a JSON file for recovery
        across process restarts.

        Args:
            path: Path to the .verdis-index-hashes.json file.
        """
        try:
            # Convert FileInfo objects to dicts for JSON serialization
            data = {
                rel_path: {"hash": info.hash, "mtime_ns": info.mtime_ns}
                for rel_path, info in self._file_hashes.items()
            }
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            logger.debug(
                "hashes_saved",
                path=str(path),
                count=len(self._file_hashes),
            )
        except OSError as e:
            logger.warning(
                "hashes_save_failed",
                path=str(path),
                error=str(e),
            )

    def load_hashes(self, path: Path) -> None:
        """Load persisted file hashes from disk.

        Attempts to restore _file_hashes from a previous .verdis-index-hashes.json
        file. If the file does not exist or is invalid, logs a debug message and
        continues with an empty hash store.

        Args:
            path: Path to the .verdis-index-hashes.json file.
        """
        if not path.exists():
            logger.debug("hashes_file_not_found", path=str(path))
            return

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self._file_hashes = {
                rel_path: FileInfo(
                    hash=item["hash"],
                    mtime_ns=item.get("mtime_ns", 0),
                )
                for rel_path, item in data.items()
            }
            logger.debug(
                "hashes_loaded",
                path=str(path),
                count=len(self._file_hashes),
            )
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as e:
            logger.warning(
                "hashes_load_failed",
                path=str(path),
                error=str(e),
            )
            self._file_hashes = {}
