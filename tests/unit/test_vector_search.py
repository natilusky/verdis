"""Tests for vector similarity search with sqlite-vec."""

from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from verdis.search.chunking import Chunk
from verdis.search.vector import VectorSearch, _blob_to_vector, _vector_to_blob


def _fake_vector(dim: int = 4, seed: float = 1.0) -> list[float]:
    """Generate a simple test vector."""
    return [seed * (i + 1) / dim for i in range(dim)]


def _chunk(
    content: str = "def hello(): pass",
    file_path: str = "src/main.py",
    start_line: int = 1,
    end_line: int = 5,
) -> Chunk:
    return Chunk(
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        content=content,
        chunk_type="function",
        language="python",
    )


def _mock_embedding_service(dimension: int = 4) -> MagicMock:
    """Create a mock EmbeddingService that returns deterministic vectors."""
    service = MagicMock()
    # Each call returns a slightly different vector based on text hash
    call_count = [0]

    async def _embed(text):
        call_count[0] += 1
        seed = hash(text) % 100 / 100.0 + 0.1
        return [seed * (i + 1) / dimension for i in range(dimension)]

    service.embed = _embed
    service.dimension = dimension
    return service


@pytest.fixture
async def engine():
    eng = create_async_engine("sqlite+aiosqlite:///:memory:")
    yield eng
    await eng.dispose()


@pytest.fixture
def session_factory(engine):
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def vector_search(session_factory):
    embed_svc = _mock_embedding_service(dimension=4)
    vs = VectorSearch(session_factory, embed_svc, dimension=4)
    await vs.create_tables()
    return vs


# ---------------------------------------------------------------------------
# Blob conversion utilities
# ---------------------------------------------------------------------------


class TestBlobConversion:
    """Test vector ↔ blob conversion."""

    def test_roundtrip(self):
        vec = [1.0, 2.0, 3.0, 4.0]
        blob = _vector_to_blob(vec)
        assert isinstance(blob, bytes)
        assert len(blob) == 16  # 4 floats × 4 bytes
        result = _blob_to_vector(blob, 4)
        assert result == pytest.approx(vec)

    def test_empty_vector(self):
        vec: list[float] = []
        blob = _vector_to_blob(vec)
        assert blob == b""


# ---------------------------------------------------------------------------
# Indexing
# ---------------------------------------------------------------------------


class TestVectorIndex:
    """Test vector indexing."""

    @pytest.mark.asyncio
    async def test_index_chunks(self, vector_search):
        chunks = [_chunk("code A"), _chunk("code B", file_path="src/b.py")]
        embeddings = [_fake_vector(4, 1.0), _fake_vector(4, 2.0)]
        count = await vector_search.index(chunks, embeddings)
        assert count == 2

    @pytest.mark.asyncio
    async def test_index_empty(self, vector_search):
        count = await vector_search.index([], [])
        assert count == 0

    @pytest.mark.asyncio
    async def test_index_mismatched_lengths(self, vector_search):
        chunks = [_chunk("a")]
        embeddings = [_fake_vector(4), _fake_vector(4)]
        with pytest.raises(ValueError, match="same length"):
            await vector_search.index(chunks, embeddings)

    @pytest.mark.asyncio
    async def test_full_reindex_clears_old_data(self, vector_search):
        chunks1 = [_chunk("old content")]
        await vector_search.index(chunks1, [_fake_vector(4, 1.0)])

        chunks2 = [_chunk("new content", file_path="src/new.py")]
        await vector_search.index(chunks2, [_fake_vector(4, 2.0)])

        # Search should only find new content
        results = await vector_search.search("new content", k=5)
        assert len(results) == 1
        assert results[0].file_path == "src/new.py"


# ---------------------------------------------------------------------------
# Searching
# ---------------------------------------------------------------------------


class TestVectorSearchQueries:
    """Test vector similarity search."""

    @pytest.mark.asyncio
    async def test_basic_search(self, vector_search):
        chunks = [
            _chunk("def authenticate(user): pass", file_path="auth.py"),
            _chunk("def calculate(x, y): pass", file_path="math.py"),
        ]
        embeddings = [_fake_vector(4, 1.0), _fake_vector(4, 3.0)]
        await vector_search.index(chunks, embeddings)

        results = await vector_search.search("authenticate user", k=2)
        assert len(results) == 2
        assert all(r.source == "vector" for r in results)
        assert all(r.score >= 0.0 for r in results)

    @pytest.mark.asyncio
    async def test_result_metadata(self, vector_search):
        chunks = [_chunk("secure_login", file_path="auth/login.py",
                         start_line=10, end_line=20)]
        await vector_search.index(chunks, [_fake_vector(4)])

        results = await vector_search.search("login", k=1)
        assert len(results) == 1
        r = results[0]
        assert r.file_path == "auth/login.py"
        assert r.start_line == 10
        assert r.end_line == 20
        assert r.chunk_id == "auth/login.py:10-20"

    @pytest.mark.asyncio
    async def test_empty_query(self, vector_search):
        results = await vector_search.search("", k=5)
        assert results == []

    @pytest.mark.asyncio
    async def test_k_limits_results(self, vector_search):
        chunks = [_chunk(f"func_{i}", file_path=f"f{i}.py") for i in range(10)]
        # Start from 1.0 to avoid zero vectors (cosine distance undefined for zero)
        embeddings = [_fake_vector(4, float(i + 1)) for i in range(10)]
        await vector_search.index(chunks, embeddings)

        results = await vector_search.search("func", k=3)
        assert len(results) <= 3


# ---------------------------------------------------------------------------
# Incremental indexing
# ---------------------------------------------------------------------------


class TestVectorIncrementalIndex:
    """Test incremental vector index updates."""

    @pytest.mark.asyncio
    async def test_incremental_update(self, vector_search):
        chunks = [
            _chunk("alpha code", file_path="a.py"),
            _chunk("beta code", file_path="b.py"),
        ]
        embeddings = [_fake_vector(4, 1.0), _fake_vector(4, 2.0)]
        await vector_search.index(chunks, embeddings)

        # Update only a.py
        updated_chunks = [_chunk("alpha v2", file_path="a.py")]
        updated_emb = [_fake_vector(4, 3.0)]
        count = await vector_search.index_incremental(updated_chunks, updated_emb)
        assert count == 1

        # b.py should still be searchable
        results = await vector_search.search("beta", k=5)
        assert any(r.file_path == "b.py" for r in results)


# ---------------------------------------------------------------------------
# Remove files
# ---------------------------------------------------------------------------


class TestVectorRemoveFiles:
    """Test file removal from vector index."""

    @pytest.mark.asyncio
    async def test_remove_files(self, vector_search):
        chunks = [
            _chunk("alpha", file_path="a.py"),
            _chunk("beta", file_path="b.py"),
        ]
        await vector_search.index(chunks, [_fake_vector(4, 1.0), _fake_vector(4, 2.0)])

        removed = await vector_search.remove_files(["a.py"])
        assert removed == 1

        results = await vector_search.search("alpha beta", k=5)
        assert all(r.file_path != "a.py" for r in results)

    @pytest.mark.asyncio
    async def test_remove_empty_list(self, vector_search):
        removed = await vector_search.remove_files([])
        assert removed == 0


# ---------------------------------------------------------------------------
# Dimension validation
# ---------------------------------------------------------------------------


class TestVectorDimensionMismatch:
    """Test embedding dimension validation."""

    @pytest.mark.asyncio
    async def test_embedding_dimension_mismatch(self, vector_search):
        """Test that embeddings with wrong dimension (e.g., 512 instead of 768)
        fail with error from dimension validation.

        Note: Fake embeddings are used intentionally since real Ollama isn't
        available in tests.
        """
        chunks = [_chunk("test content")]
        # Wrong dimension: should be 4, but we provide 5
        wrong_dim_embedding = _fake_vector(5, 1.0)
        with pytest.raises(sqlite3.OperationalError, match="Dimension mismatch"):
            await vector_search.index(chunks, [wrong_dim_embedding])
