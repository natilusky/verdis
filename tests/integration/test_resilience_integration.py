"""Integration tests for resilience modules working together.

Simulates Ollama failure scenarios and verifies the full
resilience pipeline: circuit breaker → fallback → degradation.
"""

from __future__ import annotations

import pytest

from verdis.exceptions import (
    CircuitBreakerOpenError,
    LlmOOMError,
    LlmTimeoutError,
    OllamaUnavailableError,
)
from verdis.resilience.circuit_breaker import CircuitBreaker, CircuitState
from verdis.resilience.degradation import GracefulDegradation
from verdis.resilience.fallback import FallbackChain, ModelConfig


class TestOllamaFailureScenario:
    """Integration test: Ollama failure → fallback → analysis completes."""

    @pytest.mark.asyncio
    async def test_full_fallback_on_ollama_timeout(self) -> None:
        """Simulate Ollama timeout, verify fallback to secondary model.

        Scenario:
        1. Primary model (qwen2.5-coder:14b) times out
        2. Fallback to secondary model (qwen3:4b) succeeds
        3. Result includes source_model field for transparency
        """
        call_log: list[str] = []

        async def mock_analyze(model: str, prompt: str) -> dict:
            call_log.append(model)
            if model == "qwen2.5-coder:14b":
                raise LlmTimeoutError(
                    "Timeout after 300s",
                    context={"model": model, "timeout": 300.0},
                )
            return {"findings": [], "model": model}

        chain = FallbackChain(
            [
                ModelConfig(
                    name="qwen2.5-coder:14b",
                    provider="ollama",
                    priority=0,
                ),
                ModelConfig(
                    name="qwen3:4b",
                    provider="ollama",
                    priority=1,
                ),
            ]
        )

        result, used_model = await chain.execute(mock_analyze, prompt="analyze this code")

        assert result["model"] == "qwen3:4b"
        assert used_model.name == "qwen3:4b"
        assert "qwen2.5-coder:14b" in call_log
        assert "qwen3:4b" in call_log

    @pytest.mark.asyncio
    async def test_full_fallback_on_oom(self) -> None:
        """Simulate OOM on primary, verify fallback to smaller model.

        Scenario:
        1. Primary model triggers OOM
        2. System falls back to smaller model
        3. Smaller model succeeds
        """

        async def mock_analyze(model: str, prompt: str) -> dict:
            if model == "qwen2.5-coder:14b":
                raise LlmOOMError(
                    "Out of memory",
                    context={"model": model, "available_mb": 1500},
                )
            return {"findings": [{"title": "SQL Injection"}], "model": model}

        chain = FallbackChain(
            [
                ModelConfig(
                    name="qwen2.5-coder:14b",
                    provider="ollama",
                    priority=0,
                ),
                ModelConfig(
                    name="qwen3:4b",
                    provider="ollama",
                    priority=1,
                ),
            ]
        )

        result, used_model = await chain.execute(mock_analyze, prompt="test")

        assert used_model.name == "qwen3:4b"
        assert len(result["findings"]) == 1

    @pytest.mark.asyncio
    async def test_ollama_down_skips_all_local_models(self) -> None:
        """Simulate Ollama completely down.

        Scenario:
        1. All Ollama models fail with OllamaUnavailableError
        2. Only non-Ollama models should be attempted
        3. If no cloud models, all models exhausted
        """
        call_log: list[str] = []

        async def mock_analyze(model: str, prompt: str) -> dict:
            call_log.append(model)
            if model in ("qwen2.5-coder:14b", "qwen3:4b"):
                raise OllamaUnavailableError(
                    "Cannot connect to Ollama",
                    context={"base_url": "http://localhost:11434"},
                )
            return {"findings": [], "model": model}

        chain = FallbackChain(
            [
                ModelConfig(
                    name="qwen2.5-coder:14b",
                    provider="ollama",
                    priority=0,
                ),
                ModelConfig(
                    name="qwen3:4b",
                    provider="ollama",
                    priority=1,
                ),
            ]
        )

        # All ollama models should be skipped after first unavailable
        with pytest.raises(Exception, match="models exhausted"):
            await chain.execute(mock_analyze, prompt="test")

        # First model should trigger OllamaUnavailable, second skipped
        assert "qwen2.5-coder:14b" in call_log

    @pytest.mark.asyncio
    async def test_circuit_breaker_prevents_cascading_failures(
        self,
    ) -> None:
        """Verify circuit breaker opens after threshold failures.

        Scenario:
        1. Call fails 3 times → circuit breaker opens
        2. Subsequent calls rejected immediately (no timeout wait)
        3. After recovery timeout → half-open → test call
        """
        cb = CircuitBreaker(
            "test-llm",
            failure_threshold=3,
            recovery_timeout=0.1,
        )

        call_count = 0

        async def failing_call() -> str:
            nonlocal call_count
            call_count += 1
            msg = "model overloaded"
            raise LlmTimeoutError(msg)

        # Trigger 3 failures → Open
        for _ in range(3):
            with pytest.raises(LlmTimeoutError):
                await cb.call(failing_call)

        assert cb.state == CircuitState.OPEN
        assert call_count == 3

        # Next call rejected immediately (no actual call made)
        with pytest.raises(CircuitBreakerOpenError):
            await cb.call(failing_call)

        assert call_count == 3  # No additional call made

    @pytest.mark.asyncio
    async def test_circuit_breaker_recovery(self) -> None:
        """Verify circuit breaker recovers after timeout.

        Scenario:
        1. 3 failures → Open
        2. Wait for recovery timeout
        3. Half-open allows test call
        4. Success → Closed
        """
        import time

        cb = CircuitBreaker(
            "test-recovery",
            failure_threshold=3,
            recovery_timeout=0.1,
        )

        # Trigger open
        for _ in range(3):
            cb.record_failure()
        assert cb.state == CircuitState.OPEN

        # Wait for recovery
        time.sleep(0.15)

        # Test call should succeed and close breaker
        async def success_call() -> str:
            return "ok"

        result = await cb.call(success_call)
        assert result == "ok"
        assert cb.state == CircuitState.CLOSED


class TestDegradationWithFallback:
    """Integration test: degradation + fallback working together."""

    @pytest.mark.asyncio
    async def test_degradation_reduces_context_before_fallback(
        self,
    ) -> None:
        """Verify context is reduced before model fallback.

        Scenario:
        1. Start with full context (10 search results)
        2. OOM → reduce to 50% context → retry
        3. OOM again → reduce to 25% → retry
        4. Still OOM → fallback to smaller model
        """
        gd = GracefulDegradation()
        search_results = list(range(10))

        # Level 0: full context
        assert gd.current_ratio == 1.0
        reduced = gd.reduce_context(search_results, gd.current_ratio)
        assert len(reduced) == 10

        # Level 1: 50%
        gd.advance_degradation()
        reduced = gd.reduce_context(search_results, gd.current_ratio)
        assert len(reduced) == 5

        # Level 2: 25%
        gd.advance_degradation()
        reduced = gd.reduce_context(search_results, gd.current_ratio)
        assert 2 <= len(reduced) <= 3

        # Level 3: no context
        gd.advance_degradation()
        reduced = gd.reduce_context(search_results, gd.current_ratio)
        assert len(reduced) == 0
        assert not gd.should_fallback_model()  # still at last level

        # One more advance exhausts all levels → trigger model fallback
        gd.advance_degradation()
        assert gd.should_fallback_model()

    @pytest.mark.asyncio
    async def test_end_to_end_resilient_analysis(self) -> None:
        """Full pipeline: degradation + fallback chain.

        Simulates a realistic scenario where:
        1. Primary model OOMs at full context
        2. Degrade context progressively
        3. Eventually succeed at reduced context
        """
        gd = GracefulDegradation()
        search_results = [f"result_{i}" for i in range(10)]

        attempts = 0
        final_context_size = 0

        async def analyze_with_context(model: str, prompt: str, context_size: int) -> dict:
            nonlocal attempts, final_context_size
            attempts += 1
            # Fail if context too large (simulates OOM)
            if context_size > 3:
                raise LlmOOMError(
                    f"OOM with {context_size} context items",
                    context={"context_size": context_size},
                )
            final_context_size = context_size
            return {"findings": [{"title": "Found issue"}]}

        # Try with progressive degradation
        result = None
        while not gd.should_fallback_model():
            ratio = gd.current_ratio
            context = gd.reduce_context(search_results, ratio)
            try:
                result = await analyze_with_context(
                    "qwen2.5-coder:14b",
                    "test prompt",
                    len(context),
                )
                break
            except LlmOOMError:
                gd.advance_degradation()

        assert result is not None
        assert result["findings"][0]["title"] == "Found issue"
        assert final_context_size <= 3
        assert attempts > 1  # Should have retried
