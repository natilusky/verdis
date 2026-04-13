"""Tests for embedding service (mocked OllamaClient)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from verdis.search.embeddings import (
    DEFAULT_EMBEDDING_MODEL,
    EMBEDDING_DIMENSION,
    EmbeddingError,
    EmbeddingService,
)


def _fake_vector(dim: int = 768) -> list[float]:
    """Generate a deterministic fake embedding vector."""
    return [float(i) / dim for i in range(dim)]


def _make_client_mock(*, vectors: list[list[float]] | None = None) -> MagicMock:
    """Create a mocked OllamaClient with a fake HTTP client.

    Args:
        vectors: If provided, the mock returns these vectors.
                 Otherwise returns a single _fake_vector().
    """
    mock_client = MagicMock()
    mock_http = AsyncMock()

    async def _get_client():
        return mock_http

    mock_client._get_client = _get_client

    if vectors is None:
        vectors = [_fake_vector()]

    response = MagicMock()
    response.status_code = 200
    response.raise_for_status = MagicMock()
    response.json.return_value = {"embeddings": vectors}
    mock_http.post = AsyncMock(return_value=response)

    return mock_client, mock_http


# ---------------------------------------------------------------------------
# Single embed
# ---------------------------------------------------------------------------


class TestEmbed:
    """Test single-text embedding."""

    @pytest.mark.asyncio
    async def test_embed_returns_vector(self):
        """TEST-02: Verify that embeddings are returned correctly.

        Note: Fake embeddings are used intentionally since real Ollama isn't
        available in tests.
        """
        client, _ = _make_client_mock()
        service = EmbeddingService(client)
        vector = await service.embed("def hello(): pass")
        assert len(vector) == 768
        assert isinstance(vector[0], float)

    @pytest.mark.asyncio
    async def test_embed_uses_cache(self):
        client, mock_http = _make_client_mock()
        service = EmbeddingService(client)

        v1 = await service.embed("same text")
        v2 = await service.embed("same text")

        assert v1 == v2
        # Should only call Ollama once
        assert mock_http.post.call_count == 1
        assert service.cache_size == 1

    @pytest.mark.asyncio
    async def test_embed_different_texts_not_cached(self):
        client, mock_http = _make_client_mock()
        service = EmbeddingService(client)

        await service.embed("text A")
        await service.embed("text B")

        assert mock_http.post.call_count == 2
        assert service.cache_size == 2

    @pytest.mark.asyncio
    async def test_embed_detects_dimension(self):
        vec = [1.0] * 512
        client, _ = _make_client_mock(vectors=[vec])
        service = EmbeddingService(client)

        assert service.dimension == EMBEDDING_DIMENSION  # Before first call
        await service.embed("test")
        assert service.dimension == 512  # After first call

    @pytest.mark.asyncio
    async def test_embed_raises_on_connection_error(self):
        client, mock_http = _make_client_mock()
        mock_http.post.side_effect = httpx.ConnectError("refused")
        service = EmbeddingService(client)

        with pytest.raises(EmbeddingError, match="Cannot connect"):
            await service.embed("test")

    @pytest.mark.asyncio
    async def test_embed_raises_on_timeout(self):
        client, mock_http = _make_client_mock()
        mock_http.post.side_effect = httpx.TimeoutException("timed out")
        service = EmbeddingService(client)

        with pytest.raises(EmbeddingError, match="timed out"):
            await service.embed("test")


# ---------------------------------------------------------------------------
# Batch embed
# ---------------------------------------------------------------------------


class TestEmbedBatch:
    """Test batch embedding."""

    @pytest.mark.asyncio
    async def test_batch_embed_returns_all_vectors(self):
        vecs = [_fake_vector() for _ in range(3)]
        client, _ = _make_client_mock(vectors=vecs)
        service = EmbeddingService(client, batch_size=10)

        results = await service.embed_batch(["a", "b", "c"])
        assert len(results) == 3
        assert all(len(v) == 768 for v in results)

    @pytest.mark.asyncio
    async def test_batch_uses_cache(self):
        vecs = [_fake_vector()]
        client, mock_http = _make_client_mock(vectors=vecs)
        service = EmbeddingService(client, batch_size=10)

        # Pre-cache one text
        await service.embed("cached text")
        assert mock_http.post.call_count == 1

        # Batch with a mix of cached + new
        new_vecs = [_fake_vector()]
        response2 = MagicMock()
        response2.status_code = 200
        response2.raise_for_status = MagicMock()
        response2.json.return_value = {"embeddings": new_vecs}
        mock_http.post = AsyncMock(return_value=response2)

        results = await service.embed_batch(["cached text", "new text"])
        assert len(results) == 2
        # Only "new text" should trigger an API call
        assert mock_http.post.call_count == 1

    @pytest.mark.asyncio
    async def test_batch_empty_input(self):
        client, _ = _make_client_mock()
        service = EmbeddingService(client)
        results = await service.embed_batch([])
        assert results == []

    @pytest.mark.asyncio
    async def test_batch_respects_batch_size(self):
        """Texts are split into batches of batch_size."""
        # 5 texts with batch_size=2 → 3 batches
        vecs = [_fake_vector() for _ in range(5)]
        client, mock_http = _make_client_mock(vectors=vecs[:2])
        service = EmbeddingService(client, batch_size=2)

        # Set up responses for each batch
        call_count = 0
        batch_sizes = [2, 2, 1]

        async def _post(*args, **kwargs):
            nonlocal call_count
            n = batch_sizes[call_count] if call_count < len(batch_sizes) else 1
            call_count += 1
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            resp.json.return_value = {"embeddings": [_fake_vector() for _ in range(n)]}
            return resp

        mock_http.post = _post
        results = await service.embed_batch(["a", "b", "c", "d", "e"])
        assert len(results) == 5
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_batch_with_progress_callback(self):
        vecs = [_fake_vector() for _ in range(3)]
        client, _ = _make_client_mock(vectors=vecs)
        service = EmbeddingService(client, batch_size=10)

        progress_calls = []

        def on_progress(completed, total):
            progress_calls.append((completed, total))

        await service.embed_batch(["a", "b", "c"], progress_callback=on_progress)
        assert len(progress_calls) >= 1
        assert progress_calls[-1] == (3, 3)


# ---------------------------------------------------------------------------
# Properties and utilities
# ---------------------------------------------------------------------------


class TestServiceProperties:
    """Test service property accessors."""

    def test_model_name(self):
        client, _ = _make_client_mock()
        service = EmbeddingService(client)
        assert service.model == DEFAULT_EMBEDDING_MODEL

    def test_custom_model(self):
        client, _ = _make_client_mock()
        service = EmbeddingService(client, model="custom-model:latest")
        assert service.model == "custom-model:latest"

    def test_clear_cache(self):
        client, _ = _make_client_mock()
        service = EmbeddingService(client)
        service._cache["test"] = [1.0, 2.0]
        assert service.cache_size == 1
        service.clear_cache()
        assert service.cache_size == 0

    def test_cache_key_deterministic(self):
        key1 = EmbeddingService._cache_key("hello world")
        key2 = EmbeddingService._cache_key("hello world")
        assert key1 == key2

    def test_cache_key_differs_for_different_text(self):
        key1 = EmbeddingService._cache_key("hello")
        key2 = EmbeddingService._cache_key("world")
        assert key1 != key2


# ---------------------------------------------------------------------------
# Invalid model and error handling
# ---------------------------------------------------------------------------


class TestEmbeddingErrorHandling:
    """Test error handling for invalid models and cache eviction."""

    @pytest.mark.asyncio
    async def test_invalid_embedding_model(self):
        """TEST-25 (LOW): Test when Ollama returns an error for unknown model.
        Verify EmbeddingError is raised with descriptive message.
        """
        client, mock_http = _make_client_mock()
        response = MagicMock()
        response.status_code = 404
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "404 Not Found", request=MagicMock(), response=response
        )
        mock_http.post.side_effect = response.raise_for_status
        service = EmbeddingService(client, model="unknown-model:latest")

        with pytest.raises(EmbeddingError):
            await service.embed("test")

    @pytest.mark.asyncio
    async def test_lru_cache_eviction(self):
        """TEST-07 (MEDIUM): Verify LRU cache eviction works correctly.
        Set max_cache_size=3, embed 5 different texts, verify cache_size is 3.
        Verify the most recent 3 are cached, oldest 2 are evicted.
        """
        client, mock_http = _make_client_mock()
        service = EmbeddingService(client, max_cache_size=3)

        # Embed 5 different texts
        texts = ["text_1", "text_2", "text_3", "text_4", "text_5"]
        for text in texts:
            await service.embed(text)

        # Cache size should be limited to 3
        assert service.cache_size == 3

        # The oldest texts (text_1, text_2) should be evicted
        # We can verify by checking that re-embedding them calls Ollama again
        initial_calls = mock_http.post.call_count
        await service.embed("text_1")  # Should trigger new API call
        assert mock_http.post.call_count > initial_calls
