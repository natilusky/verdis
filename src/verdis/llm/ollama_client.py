# pyright: reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false
"""Ollama HTTP client for Verdis.

Handles health checks, model listing, and LLM generation
with retry logic and friendly error messages.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = structlog.get_logger(__name__)


class OllamaConnectionError(Exception):
    """Raised when Ollama is not reachable."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        super().__init__(f"Cannot connect to Ollama at {base_url}. Start it with: ollama serve")


class OllamaModelNotFoundError(Exception):
    """Raised when requested model is not available."""

    def __init__(self, model: str) -> None:
        self.model = model
        super().__init__(f"Model '{model}' not found. Pull it with: ollama pull {model}")


class OllamaTimeoutError(Exception):
    """Raised when Ollama request times out."""

    def __init__(self, timeout: float) -> None:
        self.timeout = timeout
        super().__init__(
            f"Ollama request timed out after {timeout}s. "
            "Try increasing --timeout or using a smaller model."
        )


@dataclass
class ModelInfo:
    """Information about an available Ollama model."""

    name: str
    size: int  # bytes
    digest: str
    modified_at: str
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def size_gb(self) -> float:
        """Return model size in GB."""
        return self.size / (1024**3)


@dataclass
class GenerateResponse:
    """Response from Ollama generate endpoint."""

    model: str
    response: str
    done: bool
    total_duration: int = 0  # nanoseconds
    load_duration: int = 0
    prompt_eval_count: int = 0
    eval_count: int = 0
    eval_duration: int = 0

    @property
    def tokens_per_second(self) -> float:
        """Calculate generation speed."""
        if self.eval_duration == 0:
            return 0.0
        return self.eval_count / (self.eval_duration / 1e9)

    @property
    def total_seconds(self) -> float:
        """Total request duration in seconds."""
        return self.total_duration / 1e9


class OllamaClient:
    """HTTP client for Ollama API.

    Handles connection management, retries, and provides
    friendly error messages for common failure modes.
    """

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
    ) -> None:
        if base_url is None or timeout is None:
            try:
                from verdis.config import get_config

                cfg = get_config()
                if base_url is None:
                    base_url = str(cfg.models.ollama_endpoint).rstrip("/")
                if timeout is None:
                    timeout = float(cfg.models.inference_timeout)
            except Exception:
                if base_url is None:
                    base_url = "http://localhost:11434"
                if timeout is None:
                    timeout = 300.0
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create the HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout, connect=10.0),
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def health_check(self) -> bool:
        """Check if Ollama is running and accessible.

        Returns:
            True if Ollama is healthy, False otherwise.
        """
        try:
            client = await self._get_client()
            response = await client.get("/api/tags", timeout=5.0)
            return response.status_code == 200  # noqa: PLR2004
        except (httpx.ConnectError, httpx.TimeoutException):
            return False
        except Exception:
            logger.warning("unexpected_health_check_error", exc_info=True)
            return False

    async def list_models(self) -> list[ModelInfo]:
        """List all available models.

        Returns:
            List of ModelInfo objects for each available model.

        Raises:
            OllamaConnectionError: If Ollama is not reachable.
        """
        try:
            client = await self._get_client()
            response = await client.get("/api/tags")
            response.raise_for_status()
            data = response.json()
            return [
                ModelInfo(
                    name=m["name"],
                    size=m.get("size", 0),
                    digest=m.get("digest", ""),
                    modified_at=m.get("modified_at", ""),
                    details=m.get("details", {}),
                )
                for m in data.get("models", [])
            ]
        except httpx.ConnectError:
            raise OllamaConnectionError(self.base_url) from None

    async def model_exists(self, model: str) -> bool:
        """Check if a specific model is available.

        Args:
            model: Model name to check.

        Returns:
            True if model exists locally.
        """
        models = await self.list_models()
        model_names = [m.name for m in models]
        # Check both exact match and prefix match (e.g., "gemma4:26b" matches "gemma4:26b-latest")
        return any(m == model or m.startswith(f"{model}") for m in model_names)

    @retry(
        retry=retry_if_exception_type(httpx.TimeoutException),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        reraise=True,
    )
    async def generate(
        self,
        model: str,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.3,
        max_tokens: int | None = None,
        format: dict[str, Any] | None = None,
        options: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> GenerateResponse:
        """Send a generation request to Ollama.

        Args:
            model: Model name to use.
            prompt: The prompt text.
            system: Optional system prompt.
            temperature: Sampling temperature (0.0-2.0).
            max_tokens: Maximum tokens to generate.
            format: Optional JSON schema for constrained decoding (Ollama v0.5+).
            options: Additional Ollama options.
            timeout: Per-request timeout override (uses client default if None).

        Returns:
            GenerateResponse with the model's output.

        Raises:
            OllamaConnectionError: If Ollama is not reachable.
            OllamaModelNotFoundError: If model is not available.
            OllamaTimeoutError: If request exceeds timeout.
        """
        start_time = time.monotonic()

        merged_options = {
            "temperature": temperature,
            "num_ctx": 4096,
            "num_predict": 2048,
            **(options or {}),
        }

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": merged_options,
        }
        if system is not None:
            payload["system"] = system
        if max_tokens is not None:
            payload["options"]["num_predict"] = max_tokens
        if format is not None:
            payload["format"] = format

        request_timeout = timeout if timeout is not None else self.timeout

        try:
            client = await self._get_client()
            response = await client.post(
                "/api/generate",
                json=payload,
                timeout=httpx.Timeout(request_timeout, connect=10.0),
            )

            if response.status_code == 404:  # noqa: PLR2004
                raise OllamaModelNotFoundError(model)

            response.raise_for_status()
            data = response.json()

            elapsed = time.monotonic() - start_time
            result = GenerateResponse(
                model=data.get("model", model),
                response=data.get("response", ""),
                done=data.get("done", True),
                total_duration=data.get("total_duration", 0),
                load_duration=data.get("load_duration", 0),
                prompt_eval_count=data.get("prompt_eval_count", 0),
                eval_count=data.get("eval_count", 0),
                eval_duration=data.get("eval_duration", 0),
            )

            logger.info(
                "ollama_generate",
                model=model,
                prompt_tokens=result.prompt_eval_count,
                completion_tokens=result.eval_count,
                tokens_per_sec=round(result.tokens_per_second, 1),
                elapsed_sec=round(elapsed, 2),
            )

            if elapsed > 30:
                logger.warning(
                    "slow_ollama_response",
                    model=model,
                    elapsed_sec=round(elapsed, 2),
                )

            return result

        except httpx.ConnectError:
            raise OllamaConnectionError(self.base_url) from None
        except httpx.TimeoutException:
            raise OllamaTimeoutError(request_timeout) from None

    async def generate_stream(
        self,
        model: str,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.3,
        options: dict[str, Any] | None = None,
    ) -> AsyncIterator[str]:
        """Stream tokens from Ollama generate endpoint.

        Yields:
            Individual token strings as they arrive.
        """
        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": temperature,
                **(options or {}),
            },
        }
        if system is not None:
            payload["system"] = system

        try:
            client = await self._get_client()
            async with client.stream("POST", "/api/generate", json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    token = data.get("response", "")
                    if token:
                        yield token
                    if data.get("done", False):
                        break
        except httpx.ConnectError:
            raise OllamaConnectionError(self.base_url) from None
        except httpx.TimeoutException:
            raise OllamaTimeoutError(self.timeout) from None
