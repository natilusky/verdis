"""Tests for OllamaClient with mocked HTTP."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from verdis.llm.ollama_client import (
    OllamaClient,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
)


@pytest.fixture
def client():
    return OllamaClient(base_url="http://localhost:11434", timeout=10.0)


class TestHealthCheck:
    @pytest.mark.asyncio
    async def test_healthy_when_ollama_running(self, client):
        mock_response = AsyncMock()
        mock_response.status_code = 200
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock.return_value = mock_client
            assert await client.health_check() is True

    @pytest.mark.asyncio
    async def test_unhealthy_when_connection_refused(self, client):
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(side_effect=httpx.ConnectError("refused"))
            mock.return_value = mock_client
            assert await client.health_check() is False

    @pytest.mark.asyncio
    async def test_unhealthy_when_timeout(self, client):
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(
                side_effect=httpx.TimeoutException("timeout")
            )
            mock.return_value = mock_client
            assert await client.health_check() is False


class TestListModels:
    @pytest.mark.asyncio
    async def test_returns_model_list(self, client):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "models": [
                {
                    "name": "gemma4:26b",
                    "size": 15_000_000_000,
                    "digest": "abc123",
                    "modified_at": "2026-01-01",
                    "details": {},
                }
            ]
        }
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock.return_value = mock_client
            models = await client.list_models()
            assert len(models) == 1
            assert models[0].name == "gemma4:26b"
            assert models[0].size_gb > 0

    @pytest.mark.asyncio
    async def test_raises_on_connection_error(self, client):
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(
                side_effect=httpx.ConnectError("refused")
            )
            mock.return_value = mock_client
            with pytest.raises(OllamaConnectionError):
                await client.list_models()


class TestGenerate:
    @pytest.mark.asyncio
    async def test_successful_generation(self, client):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "model": "gemma4:26b",
            "response": '[{"title": "test"}]',
            "done": True,
            "total_duration": 5_000_000_000,
            "eval_count": 100,
            "eval_duration": 2_000_000_000,
            "prompt_eval_count": 50,
        }
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock.return_value = mock_client
            result = await client.generate("gemma4:26b", "analyze this")
            assert result.response == '[{"title": "test"}]'
            assert result.done is True
            assert result.tokens_per_second == 50.0

    @pytest.mark.asyncio
    async def test_raises_on_model_not_found(self, client):
        mock_response = MagicMock()
        mock_response.status_code = 404
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock.return_value = mock_client
            with pytest.raises(OllamaModelNotFoundError):
                await client.generate("nonexistent:model", "test")

    @pytest.mark.asyncio
    async def test_raises_on_connection_error(self, client):
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(
                side_effect=httpx.ConnectError("refused")
            )
            mock.return_value = mock_client
            with pytest.raises(OllamaConnectionError):
                await client.generate("gemma4:26b", "test")

    @pytest.mark.asyncio
    async def test_raises_on_timeout(self, client):
        with patch.object(client, "_get_client") as mock:
            mock_client = AsyncMock()
            mock_client.post = AsyncMock(
                side_effect=httpx.TimeoutException("timeout")
            )
            mock.return_value = mock_client
            with pytest.raises(OllamaTimeoutError):
                await client.generate("gemma4:26b", "test")


class TestHealthCheckRespx:
    @pytest.mark.asyncio
    async def test_ollama_health_check_with_respx(self):
        """Use respx to mock Ollama /api/tags and verify health_check returns True."""
        import respx

        transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"models": []}))
        mock_http = httpx.AsyncClient(
            base_url="http://localhost:11434", transport=transport,
        )
        client = OllamaClient(base_url="http://localhost:11434", timeout=10.0)
        client._client = mock_http
        result = await client.health_check()
        assert result is True
        await client.close()

    @pytest.mark.asyncio
    async def test_ollama_timeout_with_respx(self):
        """Use respx to simulate a timeout on health_check."""
        import respx

        client = OllamaClient(base_url="http://localhost:11434", timeout=10.0)
        async with respx.mock:
            respx.get("http://localhost:11434/api/tags").mock(
                side_effect=httpx.TimeoutException("simulated timeout"),
            )
            client._client = httpx.AsyncClient(
                base_url="http://localhost:11434",
            )
            result = await client.health_check()
            assert result is False
            await client.close()


class TestModelExists:
    @pytest.mark.asyncio
    async def test_model_found(self, client):
        with patch.object(client, "list_models") as mock:
            from verdis.llm.ollama_client import ModelInfo
            mock.return_value = [
                ModelInfo(
                    name="gemma4:26b",
                    size=15_000_000_000,
                    digest="abc",
                    modified_at="2026-01-01",
                )
            ]
            assert await client.model_exists("gemma4:26b") is True

    @pytest.mark.asyncio
    async def test_model_not_found(self, client):
        with patch.object(client, "list_models") as mock:
            mock.return_value = []
            assert await client.model_exists("gemma4:26b") is False
