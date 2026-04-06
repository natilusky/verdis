"""Tests for OllamaClient.generate_stream()."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from verdis.llm.ollama_client import (
    OllamaClient,
    OllamaConnectionError,
    OllamaTimeoutError,
)


def _mock_http_client_with_lines(lines: list[str]) -> AsyncMock:
    """Build a mock httpx.AsyncClient whose .stream() yields the given lines."""
    mock_response = AsyncMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.aiter_lines = MagicMock(return_value=_async_iter(lines))

    mock_stream_ctx = AsyncMock()
    mock_stream_ctx.__aenter__ = AsyncMock(return_value=mock_response)
    mock_stream_ctx.__aexit__ = AsyncMock(return_value=False)

    mock_http = AsyncMock()
    mock_http.stream = MagicMock(return_value=mock_stream_ctx)
    return mock_http


class TestGenerateStream:
    @pytest.fixture
    def client(self):
        return OllamaClient(base_url="http://localhost:11434", timeout=30.0)

    @pytest.mark.asyncio
    async def test_yields_tokens(self, client):
        """Test that generate_stream yields individual tokens."""
        lines = [
            '{"response": "Hello", "done": false}',
            '{"response": " world", "done": false}',
            '{"response": "!", "done": true}',
        ]
        mock_http = _mock_http_client_with_lines(lines)

        with patch.object(client, "_get_client", return_value=mock_http):
            tokens = [
                token async for token in client.generate_stream("test-model", "Hello")
            ]

        assert tokens == ["Hello", " world", "!"]

    @pytest.mark.asyncio
    async def test_skips_empty_lines(self, client):
        """Test that empty lines are skipped."""
        lines = [
            "",
            '{"response": "token", "done": true}',
        ]
        mock_http = _mock_http_client_with_lines(lines)

        with patch.object(client, "_get_client", return_value=mock_http):
            tokens = [
                token async for token in client.generate_stream("test-model", "test")
            ]

        assert tokens == ["token"]

    @pytest.mark.asyncio
    async def test_stops_on_done(self, client):
        """Test that streaming stops when done=true."""
        lines = [
            '{"response": "first", "done": false}',
            '{"response": "", "done": true}',
            '{"response": "should not appear", "done": false}',
        ]
        mock_http = _mock_http_client_with_lines(lines)

        with patch.object(client, "_get_client", return_value=mock_http):
            tokens = [
                token async for token in client.generate_stream("test-model", "test")
            ]

        assert tokens == ["first"]

    @pytest.mark.asyncio
    async def test_raises_on_connection_error(self, client):
        """Test that connection errors are wrapped."""
        mock_http = AsyncMock()
        mock_http.stream = MagicMock(
            side_effect=httpx.ConnectError("Connection refused"),
        )

        with patch.object(client, "_get_client", return_value=mock_http), \
             pytest.raises(OllamaConnectionError):
            async for _ in client.generate_stream("test-model", "test"):
                pass

    @pytest.mark.asyncio
    async def test_raises_on_timeout(self, client):
        """Test that timeout errors are wrapped."""
        mock_http = AsyncMock()
        mock_http.stream = MagicMock(
            side_effect=httpx.TimeoutException("Timed out"),
        )

        with patch.object(client, "_get_client", return_value=mock_http), \
             pytest.raises(OllamaTimeoutError):
            async for _ in client.generate_stream("test-model", "test"):
                pass

    @pytest.mark.asyncio
    async def test_passes_system_prompt(self, client):
        """Test that system prompt is included in the payload."""
        lines = ['{"response": "ok", "done": true}']
        mock_http = _mock_http_client_with_lines(lines)

        with patch.object(client, "_get_client", return_value=mock_http):
            async for _ in client.generate_stream(
                "test-model", "test", system="You are helpful"
            ):
                pass

        call_kwargs = mock_http.stream.call_args
        payload = call_kwargs.kwargs.get("json") or call_kwargs[1].get("json")
        assert payload["system"] == "You are helpful"


async def _async_iter(items):
    """Helper to create an async iterator from a list."""
    for item in items:
        yield item
