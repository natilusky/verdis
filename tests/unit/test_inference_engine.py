"""Tests for InferenceEngine."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from verdis.llm.inference import InferenceEngine
from verdis.llm.ollama_client import GenerateResponse, OllamaClient


@pytest.fixture
def mock_client():
    client = AsyncMock(spec=OllamaClient)
    client.timeout = 300.0
    return client


@pytest.fixture
def engine(mock_client):
    return InferenceEngine(
        client=mock_client,
        default_model="qwen2.5-coder:14b",
        fallback_model="qwen3:4b",
    )


class TestIsReady:
    @pytest.mark.asyncio
    async def test_ready_with_primary_model(self, engine, mock_client):
        mock_client.health_check.return_value = True
        mock_client.model_exists.return_value = True
        assert await engine.is_ready() is True

    @pytest.mark.asyncio
    async def test_not_ready_when_ollama_down(self, engine, mock_client):
        mock_client.health_check.return_value = False
        assert await engine.is_ready() is False

    @pytest.mark.asyncio
    async def test_ready_with_fallback_model(self, engine, mock_client):
        mock_client.health_check.return_value = True
        mock_client.model_exists.side_effect = [False, True]
        assert await engine.is_ready() is True


class TestAnalyze:
    @pytest.mark.asyncio
    async def test_analyze_returns_response(self, engine, mock_client):
        mock_client.model_exists.return_value = True
        mock_client.generate.return_value = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="[{\"title\": \"test\"}]",
            done=True,
        )
        result = await engine.analyze("test prompt", model="qwen2.5-coder:14b")
        assert result.response == '[{"title": "test"}]'

    @pytest.mark.asyncio
    async def test_analyze_uses_specified_model(self, engine, mock_client):
        mock_client.generate.return_value = GenerateResponse(
            model="custom:model",
            response="ok",
            done=True,
        )
        await engine.analyze("test", model="custom:model")
        mock_client.generate.assert_called_once()
        call_args = mock_client.generate.call_args
        assert call_args.kwargs["model"] == "custom:model"

    @pytest.mark.asyncio
    async def test_analyze_passes_timeout(self, engine, mock_client):
        """Test that timeout is passed to generate() without mutating client."""
        mock_client.generate.return_value = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="ok",
            done=True,
        )
        mock_client.model_exists.return_value = True
        await engine.analyze("test", timeout=600.0)
        call_args = mock_client.generate.call_args
        assert call_args.kwargs["timeout"] == 600.0
        # Verify client state was not mutated
        assert mock_client.timeout == 300.0

    @pytest.mark.asyncio
    async def test_analyze_passes_system_prompt(self, engine, mock_client):
        mock_client.generate.return_value = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="ok",
            done=True,
        )
        mock_client.model_exists.return_value = True
        await engine.analyze("test", system="You are a reviewer")
        call_args = mock_client.generate.call_args
        assert call_args.kwargs["system"] == "You are a reviewer"

    @pytest.mark.asyncio
    async def test_analyze_auto_selects_model(self, engine, mock_client):
        """Test that analyze picks the best available model if none specified."""
        mock_client.model_exists.return_value = True
        mock_client.generate.return_value = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="ok",
            done=True,
        )
        await engine.analyze("test")
        call_args = mock_client.generate.call_args
        assert call_args.kwargs["model"] == "qwen2.5-coder:14b"


class TestAnalyzeDefaultModel:
    @pytest.mark.asyncio
    async def test_analyze_with_empty_model_uses_default(self, engine, mock_client):
        """InferenceEngine with default model: analyze without explicit model uses it."""
        mock_client.model_exists.return_value = True
        mock_client.generate.return_value = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="default model used",
            done=True,
        )
        result = await engine.analyze("test prompt")
        call_args = mock_client.generate.call_args
        assert call_args.kwargs["model"] == "qwen2.5-coder:14b"
        assert result.response == "default model used"


class TestBuildPrompt:
    def test_builds_prompt_with_placeholders(self, engine):
        template = "Analyze {file_path} in {language}:\n{code_snippet}\nContext: {project_context}"
        result = engine.build_analysis_prompt(
            code="print('hello')",
            file_path="test.py",
            language="python",
            template=template,
        )
        assert "test.py" in result
        assert "python" in result
        assert "print('hello')" in result
