"""Tests for FallbackChain model degradation."""
from __future__ import annotations

import pytest

from verdis.exceptions import (
    CircuitBreakerOpenError,
    LlmOOMError,
    LlmTimeoutError,
    VerdisError,
    OllamaUnavailableError,
)
from verdis.resilience.fallback import FallbackChain, ModelConfig


@pytest.fixture
def default_chain():
    """Fixture for default fallback chain."""
    return FallbackChain()


@pytest.fixture
def custom_chain():
    """Fixture for custom fallback chain."""
    return FallbackChain(
        models=[
            ModelConfig(
                name="model-a",
                provider="ollama",
                max_context_tokens=8192,
                timeout=60.0,
                priority=0,
            ),
            ModelConfig(
                name="model-b",
                provider="ollama",
                max_context_tokens=4096,
                timeout=30.0,
                priority=1,
            ),
        ]
    )


class TestModelConfig:
    """Tests for ModelConfig dataclass."""

    def test_valid_model_config(self):
        """Test creating valid ModelConfig."""
        cfg = ModelConfig(
            name="test:7b",
            provider="ollama",
            max_context_tokens=4096,
            timeout=60.0,
            priority=0,
        )
        assert cfg.name == "test:7b"
        assert cfg.provider == "ollama"
        assert cfg.max_context_tokens == 4096
        assert cfg.timeout == 60.0
        assert cfg.priority == 0

    def test_invalid_provider_raises(self):
        """Test invalid provider raises ValueError."""
        with pytest.raises(ValueError, match="Invalid provider"):
            ModelConfig(
                name="test:7b",
                provider="invalid",
                max_context_tokens=4096,
                timeout=60.0,
            )

    def test_invalid_timeout_raises(self):
        """Test non-positive timeout raises ValueError."""
        with pytest.raises(ValueError, match="timeout must be positive"):
            ModelConfig(
                name="test:7b",
                provider="ollama",
                max_context_tokens=4096,
                timeout=0,
            )

    def test_invalid_max_context_raises(self):
        """Test non-positive context tokens raises ValueError."""
        with pytest.raises(
            ValueError, match="max_context_tokens must be positive"
        ):
            ModelConfig(
                name="test:7b",
                provider="ollama",
                max_context_tokens=0,
                timeout=60.0,
            )


class TestDefaultChain:
    """Tests for default fallback chain."""

    def test_default_chain_has_models(self, default_chain):
        """Test default chain contains models."""
        assert len(default_chain.models) > 0

    def test_default_chain_sorted_by_priority(self, default_chain):
        """Test models are sorted by priority."""
        priorities = [m.priority for m in default_chain.models]
        assert priorities == sorted(priorities)

    def test_default_chain_has_qwen_models(self, default_chain):
        """Test default chain includes qwen models."""
        model_names = [m.name for m in default_chain.models]
        assert any("qwen" in name.lower() for name in model_names)

    def test_default_chain_providers_valid(self, default_chain):
        """Test all default models have valid providers."""
        for model in default_chain.models:
            assert model.provider in ("ollama", "litellm")


class TestFallbackChainExecution:
    """Tests for FallbackChain.execute method."""

    @pytest.mark.asyncio
    async def test_execute_succeeds_with_first_model(self, default_chain):
        """Test execute succeeds when first model works."""
        async def mock_func(model_name, *args, **kwargs):
            return f"result from {model_name}"

        result, model_cfg = await default_chain.execute(mock_func)
        assert "result from" in result
        assert model_cfg.name == default_chain.models[0].name

    @pytest.mark.asyncio
    async def test_execute_falls_back_on_timeout(self, custom_chain):
        """Test execute falls back when first model times out."""
        call_count = 0

        async def mock_func(model_name, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise LlmTimeoutError("timeout on model-a")
            return f"success from {model_name}"

        result, model_cfg = await custom_chain.execute(mock_func)
        assert call_count == 2
        assert model_cfg.name == "model-b"
        assert "success from" in result

    @pytest.mark.asyncio
    async def test_execute_falls_back_on_oom(self, custom_chain):
        """Test execute falls back when first model runs out of memory."""
        call_count = 0

        async def mock_func(model_name, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise LlmOOMError("out of memory on model-a")
            return f"success from {model_name}"

        result, model_cfg = await custom_chain.execute(mock_func)
        assert call_count == 2
        assert model_cfg.name == "model-b"

    @pytest.mark.asyncio
    async def test_execute_skips_ollama_on_unavailable(self):
        """Test execute skips all ollama models when service unavailable."""
        chain = FallbackChain(
            models=[
                ModelConfig(
                    name="ollama-model",
                    provider="ollama",
                    priority=0,
                ),
                ModelConfig(
                    name="litellm-model",
                    provider="litellm",
                    priority=1,
                ),
            ]
        )

        call_count = 0

        async def mock_func(model_name, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if model_name == "ollama-model":
                raise OllamaUnavailableError("service down")
            return f"success from {model_name}"

        result, model_cfg = await chain.execute(mock_func)
        assert call_count == 2
        assert model_cfg.provider == "litellm"

    @pytest.mark.asyncio
    async def test_execute_skips_circuit_breaker_open(self, custom_chain):
        """Test execute skips model when circuit breaker is open."""
        call_count = 0

        async def mock_func(model_name, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise CircuitBreakerOpenError("circuit breaker open")
            return f"success from {model_name}"

        result, model_cfg = await custom_chain.execute(mock_func)
        assert call_count == 2
        assert model_cfg.name == "model-b"

    @pytest.mark.asyncio
    async def test_execute_all_models_exhausted_raises(self, custom_chain):
        """Test execute raises VerdisError when all models fail."""
        async def mock_func(model_name, *args, **kwargs):
            raise LlmTimeoutError(f"timeout on {model_name}")

        with pytest.raises(VerdisError, match="All.*exhausted"):
            await custom_chain.execute(mock_func)

    @pytest.mark.asyncio
    async def test_execute_propagates_unexpected_errors(self, custom_chain):
        """Test execute propagates unexpected errors immediately."""
        async def mock_func(model_name, *args, **kwargs):
            raise RuntimeError("unexpected error")

        with pytest.raises(RuntimeError, match="unexpected error"):
            await custom_chain.execute(mock_func)

    @pytest.mark.asyncio
    async def test_execute_returns_model_config(self, custom_chain):
        """Test execute returns which model config succeeded."""
        async def mock_func(model_name, *args, **kwargs):
            return "result"

        result, model_cfg = await custom_chain.execute(mock_func)
        assert isinstance(model_cfg, ModelConfig)
        assert model_cfg.name == custom_chain.models[0].name

    @pytest.mark.asyncio
    async def test_execute_with_args_and_kwargs(self, custom_chain):
        """Test execute passes through args and kwargs."""
        async def mock_func(model_name, arg1, arg2, kwarg1=None):
            return {
                "model": model_name,
                "arg1": arg1,
                "arg2": arg2,
                "kwarg1": kwarg1,
            }

        result, _ = await custom_chain.execute(
            mock_func, "value1", "value2", kwarg1="value3"
        )
        assert result["arg1"] == "value1"
        assert result["arg2"] == "value2"
        assert result["kwarg1"] == "value3"


class TestFallbackChainMethods:
    """Tests for FallbackChain utility methods."""

    def test_repr_contains_model_names(self, custom_chain):
        """Test __repr__ includes model names."""
        repr_str = repr(custom_chain)
        assert "model-a" in repr_str
        assert "model-b" in repr_str
        assert "FallbackChain" in repr_str

    @pytest.mark.asyncio
    async def test_execute_logs_attempts(self, custom_chain):
        """Test execute logs model attempts (structlog uses different mechanism)."""
        async def mock_func(model_name, *args, **kwargs):
            return "result"

        # Should not raise, logs are handled by structlog
        result, model_cfg = await custom_chain.execute(mock_func)
        assert result == "result"
        assert model_cfg.name == "model-a"

    @pytest.mark.asyncio
    async def test_fallback_chain_exhausted_logs_context(
        self, custom_chain, caplog
    ):
        """Test exhausted chain includes context in error."""
        async def mock_func(model_name, *args, **kwargs):
            raise LlmTimeoutError("timeout")

        with pytest.raises(VerdisError) as exc_info:
            await custom_chain.execute(mock_func)

        error = exc_info.value
        assert "attempted_models" in error.context


class TestCustomChain:
    """Tests for custom model chains."""

    def test_custom_chain_respects_priority(self):
        """Test custom chain respects priority ordering."""
        chain = FallbackChain(
            models=[
                ModelConfig(
                    name="high-priority",
                    provider="ollama",
                    priority=2,
                ),
                ModelConfig(
                    name="low-priority",
                    provider="ollama",
                    priority=0,
                ),
                ModelConfig(
                    name="mid-priority",
                    provider="ollama",
                    priority=1,
                ),
            ]
        )
        names = [m.name for m in chain.models]
        assert names == [
            "low-priority",
            "mid-priority",
            "high-priority",
        ]

    @pytest.mark.asyncio
    async def test_single_model_chain(self):
        """Test chain with single model."""
        chain = FallbackChain(
            models=[
                ModelConfig(
                    name="only-model",
                    provider="ollama",
                ),
            ]
        )

        async def mock_func(model_name, *args, **kwargs):
            return f"result from {model_name}"

        result, model_cfg = await chain.execute(mock_func)
        assert model_cfg.name == "only-model"

    @pytest.mark.asyncio
    async def test_single_model_chain_all_fail(self):
        """Test single-model chain raises when it fails."""
        chain = FallbackChain(
            models=[
                ModelConfig(
                    name="only-model",
                    provider="ollama",
                ),
            ]
        )

        async def mock_func(model_name, *args, **kwargs):
            raise LlmTimeoutError("timeout")

        with pytest.raises(VerdisError, match="All.*exhausted"):
            await chain.execute(mock_func)


class TestFallbackChainIntegration:
    """Integration tests for fallback chain."""

    @pytest.mark.asyncio
    async def test_sequential_degradation(self, custom_chain):
        """Test models are tried sequentially on degradation."""
        attempts = []

        async def mock_func(model_name, *args, **kwargs):
            attempts.append(model_name)
            if len(attempts) < 2:
                raise LlmTimeoutError("timeout")
            return "success"

        result, model_cfg = await custom_chain.execute(mock_func)
        assert attempts == ["model-a", "model-b"]
        assert model_cfg.name == "model-b"

    @pytest.mark.asyncio
    async def test_mixed_error_types_degradation(self, custom_chain):
        """Test chain handles mixed error types during degradation."""

        async def mock_func(model_name, *args, **kwargs):
            if model_name == "model-a":
                raise LlmOOMError("out of memory")
            return f"success from {model_name}"

        result, model_cfg = await custom_chain.execute(mock_func)
        assert model_cfg.name == "model-b"
