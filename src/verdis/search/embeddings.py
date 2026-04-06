"""Embedding service for code search.

Wraps Ollama's embedding API (nomic-embed-code) with in-memory
caching, batch processing, and automatic dimensionality detection.
"""

from __future__ import annotations

import hashlib
import time
from collections import OrderedDict
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.llm.ollama_client import OllamaClient

logger = structlog.get_logger(__name__)

# Default embedding model — Nomic Embed Code produces 768-dim vectors
DEFAULT_EMBEDDING_MODEL: str = "nomic-embed-code:latest"
DEFAULT_BATCH_SIZE: int = 10
DEFAULT_TIMEOUT: float = 60.0
DEFAULT_MAX_CACHE_SIZE: int = 10000
DEFAULT_BATCH_DELAY: float = 0.0
EMBEDDING_DIMENSION: int = 768


class EmbeddingError(Exception):
    """Raised when embedding generation fails."""


class EmbeddingService:
    """Generate text embeddings via Ollama.

    Features:
        - LRU in-memory SHA-256 cache (bounded size) to avoid redundant calls.
        - Batch processing in configurable chunk sizes.
        - Automatic dimensionality detection on first call.
        - Structured logging for latency and cache metrics.
        - Rate limiting via configurable batch delay.

    Args:
        client: An OllamaClient instance for HTTP communication.
        model: Ollama model name (default: nomic-embed-code:latest).
        batch_size: Number of texts per batch request.
        timeout: Per-batch timeout in seconds.
        max_cache_size: Maximum number of cached embeddings (default 10000).
        batch_delay: Delay in seconds between batch requests (default 0.0).
    """

    def __init__(
        self,
        client: OllamaClient,
        model: str = DEFAULT_EMBEDDING_MODEL,
        batch_size: int = DEFAULT_BATCH_SIZE,
        timeout: float = DEFAULT_TIMEOUT,
        max_cache_size: int = DEFAULT_MAX_CACHE_SIZE,
        batch_delay: float = DEFAULT_BATCH_DELAY,
    ) -> None:
        self._client = client
        self._model = model
        self._batch_size = batch_size
        self._timeout = timeout
        self._max_cache_size = max_cache_size
        self._batch_delay = batch_delay
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._dimension: int | None = None

    @property
    def model(self) -> str:
        """Return the embedding model name."""
        return self._model

    @property
    def dimension(self) -> int:
        """Return detected embedding dimensionality.

        Returns EMBEDDING_DIMENSION (768) before the first API call,
        then the actual detected dimension.
        """
        return self._dimension or EMBEDDING_DIMENSION

    @property
    def cache_size(self) -> int:
        """Return number of cached embeddings."""
        return len(self._cache)

    def clear_cache(self) -> None:
        """Clear the in-memory embedding cache."""
        self._cache.clear()

    def _update_cache(
        self, key: str, vector: list[float]
    ) -> None:
        """Update cache with LRU eviction policy.

        If cache exceeds max_cache_size, evicts the least recently
        used (oldest) entry.

        Args:
            key: Cache key (SHA-256 hash).
            vector: Embedding vector to cache.
        """
        if key in self._cache:
            # Move existing key to end (most recent)
            self._cache.move_to_end(key)
        else:
            # Add new key to end
            self._cache[key] = vector
            # Evict oldest if over capacity
            if len(self._cache) > self._max_cache_size:
                oldest_key = next(iter(self._cache))
                del self._cache[oldest_key]
                logger.debug(
                    "cache_eviction",
                    evicted_key=oldest_key,
                    cache_size=len(self._cache),
                )
        self._cache[key] = vector

    @staticmethod
    def _cache_key(text: str) -> str:
        """Compute SHA-256 cache key for a text string.

        Args:
            text: Input text.

        Returns:
            Hex-encoded SHA-256 digest.
        """
        return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()

    async def embed(self, text: str) -> list[float]:
        """Generate an embedding vector for a single text.

        Args:
            text: The text to embed.

        Returns:
            Embedding vector as a list of floats.

        Raises:
            EmbeddingError: If the Ollama API call fails.
        """
        key = self._cache_key(text)
        if key in self._cache:
            # Move to end for LRU ordering
            self._cache.move_to_end(key)
            return self._cache[key]

        start = time.monotonic()
        try:
            vector = await self._call_ollama(text)
        except Exception as exc:
            raise EmbeddingError(f"Failed to embed text: {exc}") from exc

        elapsed = time.monotonic() - start
        self._update_cache(key, vector)

        if self._dimension is None:
            self._dimension = len(vector)

        logger.debug(
            "embedding_generated",
            model=self._model,
            dimension=len(vector),
            latency_ms=round(elapsed * 1000, 1),
            cached=False,
        )
        return vector

    async def embed_batch(
        self,
        texts: list[str],
        *,
        progress_callback: object | None = None,
    ) -> list[list[float]]:
        """Generate embeddings for multiple texts with batching.

        Checks cache first; only sends uncached texts to Ollama.
        Processes uncached texts in chunks of batch_size.

        Args:
            texts: List of texts to embed.
            progress_callback: Optional callable(completed, total) for progress.

        Returns:
            List of embedding vectors in the same order as input.

        Raises:
            EmbeddingError: If any batch fails.
        """
        if not texts:
            return []

        results: list[list[float] | None] = [None] * len(texts)
        uncached_indices: list[int] = []

        # Phase 1: check cache
        cache_hits = 0
        for i, text in enumerate(texts):
            key = self._cache_key(text)
            if key in self._cache:
                results[i] = self._cache[key]
                cache_hits += 1
            else:
                uncached_indices.append(i)

        logger.info(
            "embed_batch_cache_check",
            total=len(texts),
            cache_hits=cache_hits,
            to_embed=len(uncached_indices),
        )

        # Phase 2: batch embed uncached texts
        # NOTE: Batches are processed sequentially. Parallel processing could be
        # added as a future optimization but would require careful orchestration
        # of cache updates and API rate limits.
        total_uncached = len(uncached_indices)
        completed = cache_hits
        start = time.monotonic()

        for batch_idx, batch_start in enumerate(
            range(0, total_uncached, self._batch_size)
        ):
            batch_end = min(batch_start + self._batch_size, total_uncached)
            batch_indices = uncached_indices[batch_start:batch_end]
            batch_texts = [texts[i] for i in batch_indices]

            batch_start_time = time.monotonic()
            vectors = await self._call_ollama_batch(batch_texts)
            batch_elapsed = time.monotonic() - batch_start_time

            for idx, vector in zip(batch_indices, vectors, strict=True):
                results[idx] = vector
                key = self._cache_key(texts[idx])
                self._update_cache(key, vector)

            completed += len(batch_indices)

            logger.debug(
                "embed_batch_progress",
                batch_size=len(batch_texts),
                latency_ms=round(batch_elapsed * 1000, 1),
                completed=completed,
                total=len(texts),
            )

            if progress_callback is not None and callable(progress_callback):
                progress_callback(completed, len(texts))

            # Rate limiting: apply batch delay before next batch
            if self._batch_delay > 0.0 and batch_idx < (
                (total_uncached + self._batch_size - 1) // self._batch_size - 1
            ):
                await self._async_sleep(self._batch_delay)

        total_elapsed = time.monotonic() - start
        logger.info(
            "embed_batch_complete",
            total=len(texts),
            cache_hits=cache_hits,
            embedded=total_uncached,
            total_ms=round(total_elapsed * 1000, 1),
        )

        # All slots should be filled now
        return [v for v in results if v is not None]

    @staticmethod
    async def _async_sleep(delay: float) -> None:
        """Async sleep for rate limiting.

        Args:
            delay: Delay in seconds.
        """
        if delay > 0.0:
            import asyncio

            await asyncio.sleep(delay)

    def _validate_embedding(self, embedding: object) -> list[float]:
        """Validate that an embedding is a list of floats.

        Args:
            embedding: Object to validate.

        Returns:
            Validated embedding as list[float].

        Raises:
            EmbeddingError: If embedding is invalid or wrong dimension.
        """
        if not isinstance(embedding, list):
            raise EmbeddingError(
                f"Embedding must be a list, got {type(embedding).__name__}"
            )
        if not embedding:
            raise EmbeddingError("Embedding is empty")
        if not all(isinstance(x, (int, float)) for x in embedding):
            raise EmbeddingError(
                "Embedding contains non-numeric values"
            )

        # Validate dimension if known
        if self._dimension is not None and len(embedding) != self._dimension:
            raise EmbeddingError(
                f"Embedding dimension mismatch: expected "
                f"{self._dimension}, got {len(embedding)}"
            )

        return [float(x) for x in embedding]

    async def _call_ollama(self, text: str) -> list[float]:
        """Call Ollama embedding API for a single text.

        Args:
            text: Text to embed.

        Returns:
            Embedding vector.

        Raises:
            EmbeddingError: On API failure or invalid response.
        """
        import httpx

        client = await self._client._get_client()
        try:
            response = await client.post(
                "/api/embed",
                json={"model": self._model, "input": text},
                timeout=self._timeout,
            )
            response.raise_for_status()
            data = response.json()

            # Ollama returns {"embeddings": [[...]]} for /api/embed
            embeddings = data.get("embeddings")
            if embeddings and len(embeddings) > 0:
                return self._validate_embedding(embeddings[0])

            # Fallback: older API format with "embedding" key
            embedding = data.get("embedding")
            if embedding:
                return self._validate_embedding(embedding)

            msg = f"Unexpected Ollama response format: {list(data.keys())}"
            raise EmbeddingError(msg)

        except httpx.HTTPStatusError as exc:
            raise EmbeddingError(
                f"Ollama API returned {exc.response.status_code}"
            ) from exc
        except httpx.ConnectError:
            raise EmbeddingError("Cannot connect to Ollama") from None
        except httpx.TimeoutException:
            raise EmbeddingError(
                f"Ollama embedding timed out after {self._timeout}s"
            ) from None

    async def _call_ollama_batch(self, texts: list[str]) -> list[list[float]]:
        """Call Ollama embedding API for a batch of texts.

        Uses the /api/embed endpoint with multiple inputs. Validates
        each embedding's structure and dimension.

        Args:
            texts: Batch of texts to embed.

        Returns:
            List of embedding vectors.

        Raises:
            EmbeddingError: On API failure or invalid response structure.
        """
        import httpx

        client = await self._client._get_client()
        try:
            response = await client.post(
                "/api/embed",
                json={"model": self._model, "input": texts},
                timeout=self._timeout,
            )
            response.raise_for_status()
            data = response.json()

            embeddings = data.get("embeddings")
            if embeddings and len(embeddings) == len(texts):
                # Validate each embedding
                return [
                    self._validate_embedding(emb) for emb in embeddings
                ]

            # Fallback: embed one at a time if batch format not supported
            return [await self._call_ollama(text) for text in texts]

        except httpx.HTTPStatusError as exc:
            raise EmbeddingError(
                f"Ollama batch API returned {exc.response.status_code}"
            ) from exc
        except httpx.ConnectError:
            raise EmbeddingError("Cannot connect to Ollama") from None
        except httpx.TimeoutException:
            raise EmbeddingError(
                f"Ollama batch embedding timed out after {self._timeout}s"
            ) from None
