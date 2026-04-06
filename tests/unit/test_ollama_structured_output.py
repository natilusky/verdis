"""Tests for Ollama structured output via format parameter."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from verdis.llm.ollama_client import OllamaClient


@pytest.fixture
def finding_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "severity": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
        },
        "required": ["title", "severity"],
    }


@pytest.mark.asyncio
async def test_generate_with_format_sends_schema(finding_schema: dict) -> None:
    """format parameter is included in the Ollama API payload."""
    client = OllamaClient()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "model": "test",
        "response": '{"title": "Bug", "severity": "HIGH"}',
        "done": True,
        "total_duration": 1000000,
        "eval_count": 10,
        "eval_duration": 500000,
    }
    with patch.object(client, "_get_client") as mock_get:
        mock_http = AsyncMock()
        mock_http.post = AsyncMock(return_value=mock_response)
        mock_get.return_value = mock_http
        result = await client.generate(
            model="test-model",
            prompt="Analyze this code",
            format=finding_schema,
        )
        call_args = mock_http.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["format"] == finding_schema
        assert result.response == '{"title": "Bug", "severity": "HIGH"}'
    await client.close()


@pytest.mark.asyncio
async def test_generate_without_format_omits_field() -> None:
    """When format is None, it should not appear in the payload."""
    client = OllamaClient()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "model": "test",
        "response": "plain text",
        "done": True,
    }
    with patch.object(client, "_get_client") as mock_get:
        mock_http = AsyncMock()
        mock_http.post = AsyncMock(return_value=mock_response)
        mock_get.return_value = mock_http
        await client.generate(model="test-model", prompt="Hello")
        call_args = mock_http.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert "format" not in payload
    await client.close()
