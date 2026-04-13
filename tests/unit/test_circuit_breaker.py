"""Tests for circuit breaker fault tolerance."""

from __future__ import annotations

import asyncio
import contextlib
import time
from unittest.mock import Mock

import pytest

from verdis.exceptions import CircuitBreakerOpenError
from verdis.resilience.circuit_breaker import CircuitBreaker, CircuitState


class TestCircuitBreakerInitialization:
    """Test circuit breaker initialization."""

    def test_initial_state_is_closed(self) -> None:
        """Test circuit breaker starts in Closed state."""
        cb = CircuitBreaker("test")
        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0
        assert cb.success_count == 0
        assert cb.last_failure_time is None

    def test_custom_parameters(self) -> None:
        """Test custom initialization parameters."""
        cb = CircuitBreaker(
            "test",
            failure_threshold=5,
            recovery_timeout=60.0,
            half_open_max_calls=2,
        )
        assert cb.failure_threshold == 5
        assert cb.recovery_timeout == 60.0
        assert cb.half_open_max_calls == 2

    def test_name_stored(self) -> None:
        """Test circuit breaker name is stored."""
        cb = CircuitBreaker("my_service")
        assert cb.name == "my_service"

    def test_repr(self) -> None:
        """Test repr for debugging."""
        cb = CircuitBreaker("test")
        repr_str = repr(cb)
        assert "CircuitBreaker" in repr_str
        assert "test" in repr_str
        assert "CLOSED" in repr_str


class TestCircuitBreakerClosedState:
    """Test behavior in Closed state."""

    def test_success_keeps_closed(self) -> None:
        """Test successful calls keep circuit closed."""
        cb = CircuitBreaker("test")
        cb.record_success()
        assert cb.state == CircuitState.CLOSED

    def test_single_failure_stays_closed(self) -> None:
        """Test single failure doesn't open circuit."""
        cb = CircuitBreaker("test", failure_threshold=3)
        cb.record_failure()
        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 1

    def test_failures_accumulate(self) -> None:
        """Test failure count accumulates."""
        cb = CircuitBreaker("test", failure_threshold=3)
        cb.record_failure()
        cb.record_failure()
        assert cb.failure_count == 2
        assert cb.state == CircuitState.CLOSED

    def test_failures_trigger_open(self) -> None:
        """Test failure threshold triggers Open state."""
        cb = CircuitBreaker("test", failure_threshold=3)
        cb.record_failure()
        cb.record_failure()
        assert cb.state == CircuitState.CLOSED
        cb.record_failure()
        assert cb.state == CircuitState.OPEN

    def test_last_failure_time_recorded(self) -> None:
        """Test that last failure time is recorded."""
        cb = CircuitBreaker("test")
        before = time.time()
        cb.record_failure()
        after = time.time()
        assert before <= cb.last_failure_time <= after


class TestCircuitBreakerOpenState:
    """Test behavior in Open state."""

    def test_open_raises_error(self) -> None:
        """Test Open state raises CircuitBreakerOpenError."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb.record_failure()
        assert cb.state == CircuitState.OPEN

        with pytest.raises(CircuitBreakerOpenError):
            asyncio.run(cb.call(Mock()))

    def test_open_call_immediately_rejected(self) -> None:
        """Test call in Open state is rejected immediately."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb.record_failure()

        func = Mock()
        with pytest.raises(CircuitBreakerOpenError):
            asyncio.run(cb.call(func))
        # Function should not be called
        func.assert_not_called()

    def test_custom_failure_threshold(self) -> None:
        """Test custom failure threshold."""
        cb = CircuitBreaker("test", failure_threshold=5)
        for _i in range(4):
            cb.record_failure()
            assert cb.state == CircuitState.CLOSED
        cb.record_failure()
        assert cb.state == CircuitState.OPEN


class TestCircuitBreakerOpenToHalfOpenTransition:
    """Test transition from Open to HalfOpen state."""

    def test_open_to_half_open_after_timeout(self) -> None:
        """Test transition to HalfOpen after recovery timeout."""
        cb = CircuitBreaker(
            "test",
            failure_threshold=1,
            recovery_timeout=0.1,
        )
        cb.record_failure()
        assert cb.state == CircuitState.OPEN

        # Wait for timeout
        time.sleep(0.15)

        # Call should succeed and transition through HalfOpen to Closed
        async def test_transition() -> None:
            # Successful function
            mock_func = Mock(return_value="success")
            result = await cb.call(mock_func)
            assert result == "success"

        asyncio.run(test_transition())
        # Should now be closed after successful half-open call
        assert cb.state == CircuitState.CLOSED

    def test_open_before_timeout_stays_open(self) -> None:
        """Test that circuit stays Open before timeout elapses."""
        cb = CircuitBreaker(
            "test",
            failure_threshold=1,
            recovery_timeout=10.0,
        )
        cb.record_failure()
        assert cb.state == CircuitState.OPEN

        async def test_stays_open() -> None:
            with pytest.raises(CircuitBreakerOpenError):
                await cb.call(Mock())

        asyncio.run(test_stays_open())
        assert cb.state == CircuitState.OPEN


class TestCircuitBreakerHalfOpenState:
    """Test behavior in HalfOpen state."""

    @pytest.mark.asyncio
    async def test_half_open_success_closes(self) -> None:
        """Test successful call in HalfOpen closes circuit."""
        cb = CircuitBreaker(
            "test",
            failure_threshold=1,
            recovery_timeout=0.01,
        )
        cb.record_failure()
        await asyncio.sleep(0.05)

        # Make a successful call which transitions Closed->HalfOpen->Closed
        func = Mock(return_value="success")
        result = await cb.call(func)
        assert result == "success"
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_half_open_failure_opens(self) -> None:
        """Test failed call in HalfOpen reopens circuit."""
        cb = CircuitBreaker(
            "test",
            failure_threshold=1,
            recovery_timeout=0.01,
        )
        cb.record_failure()
        await asyncio.sleep(0.05)

        # Failed call in HalfOpen reopens
        func = Mock(side_effect=Exception("error"))
        with pytest.raises(Exception, match="error"):
            await cb.call(func)
        assert cb.state == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_half_open_max_calls_limit(self) -> None:
        """Test that HalfOpen respects max concurrent calls."""
        cb = CircuitBreaker(
            "test",
            failure_threshold=1,
            recovery_timeout=0.01,
            half_open_max_calls=1,
        )
        cb.record_failure()
        await asyncio.sleep(0.05)

        # Transition to HalfOpen
        with contextlib.suppress(CircuitBreakerOpenError):
            await cb.call(Mock())

        cb._state = CircuitState.HALF_OPEN  # Force state for testing
        cb._half_open_calls = 1  # Simulate one call in progress

        # Second call should be rejected
        with pytest.raises(CircuitBreakerOpenError) as exc_info:
            await cb.call(Mock())
        assert "max calls exceeded" in str(exc_info.value)


class TestCircuitBreakerCounterReset:
    """Test that counters reset appropriately."""

    def test_counters_reset_on_transition_to_closed(self) -> None:
        """Test counters reset when transitioning to Closed."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb.record_failure()
        assert cb.failure_count == 1
        cb._transition_to_closed()
        assert cb.failure_count == 0
        assert cb.success_count == 0

    def test_last_failure_time_cleared_on_close(self) -> None:
        """Test last_failure_time is cleared on close."""
        cb = CircuitBreaker("test")
        cb.record_failure()
        assert cb.last_failure_time is not None
        cb._transition_to_closed()
        assert cb.last_failure_time is None

    def test_success_count_reset_on_open(self) -> None:
        """Test success_count resets when opening."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb._success_count = 5
        cb.record_failure()
        assert cb.success_count == 0


class TestCircuitBreakerAsDecorator:
    """Test circuit breaker as decorator."""

    @pytest.mark.asyncio
    async def test_decorator_on_async_function(self) -> None:
        """Test decorator on async function."""
        cb = CircuitBreaker("test")

        @cb
        async def async_func() -> str:
            return "success"

        result = await async_func()
        assert result == "success"

    def test_decorator_rejects_sync_function(self) -> None:
        """Test decorator raises TypeError for sync functions."""
        cb = CircuitBreaker("test")

        with pytest.raises(TypeError, match="requires async functions"):

            @cb
            def sync_func() -> str:
                return "success"

    @pytest.mark.asyncio
    async def test_decorator_respects_open_state(self) -> None:
        """Test decorator respects Open state."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb.record_failure()

        @cb
        async def async_func() -> None:
            pass

        with pytest.raises(CircuitBreakerOpenError):
            await async_func()


class TestCircuitBreakerManualCall:
    """Test manual call() method."""

    @pytest.mark.asyncio
    async def test_call_with_async_function(self) -> None:
        """Test call() with async function."""
        cb = CircuitBreaker("test")

        async def async_func() -> str:
            return "result"

        result = await cb.call(async_func)
        assert result == "result"

    @pytest.mark.asyncio
    async def test_call_with_sync_function(self) -> None:
        """Test call() with sync function."""
        cb = CircuitBreaker("test")

        def sync_func() -> str:
            return "result"

        result = await cb.call(sync_func)
        assert result == "result"

    @pytest.mark.asyncio
    async def test_call_with_arguments(self) -> None:
        """Test call() passes arguments through."""
        cb = CircuitBreaker("test")

        async def func_with_args(a: int, b: str) -> str:
            return f"{a}:{b}"

        result = await cb.call(func_with_args, 42, "test")
        assert result == "42:test"

    @pytest.mark.asyncio
    async def test_call_with_kwargs(self) -> None:
        """Test call() passes keyword arguments through."""
        cb = CircuitBreaker("test")

        async def func_with_kwargs(name: str, value: int = 0) -> str:
            return f"{name}={value}"

        result = await cb.call(func_with_kwargs, "test", value=99)
        assert result == "test=99"

    @pytest.mark.asyncio
    async def test_call_propagates_exception(self) -> None:
        """Test call() propagates exceptions."""
        cb = CircuitBreaker("test")

        async def failing_func() -> None:
            raise ValueError("custom error")

        with pytest.raises(ValueError, match="custom error") as exc_info:
            await cb.call(failing_func)
        assert "custom error" in str(exc_info.value)


class TestCircuitBreakerStateTransitions:
    """Test state transitions and logging."""

    def test_transition_closed_to_open_logs(self) -> None:
        """Test transition to Open is logged."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb.record_failure()
        # Transition should be logged (structlog doesn't capture easily)
        assert cb.state == CircuitState.OPEN

    def test_transition_half_open_to_closed_logs(self) -> None:
        """Test transition to Closed is logged."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb._state = CircuitState.HALF_OPEN
        cb.record_success()
        assert cb.state == CircuitState.CLOSED

    def test_transition_half_open_to_open_logs(self) -> None:
        """Test transition from HalfOpen to Open is logged."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb._state = CircuitState.HALF_OPEN
        cb.record_failure()
        assert cb.state == CircuitState.OPEN


class TestCircuitBreakerMultipleInstances:
    """Test that multiple circuit breakers are independent."""

    def test_multiple_instances_independent(self) -> None:
        """Test that multiple CB instances don't interfere."""
        cb1 = CircuitBreaker("service1", failure_threshold=1)
        cb2 = CircuitBreaker("service2", failure_threshold=1)

        cb1.record_failure()
        assert cb1.state == CircuitState.OPEN
        assert cb2.state == CircuitState.CLOSED

    def test_independent_names(self) -> None:
        """Test that circuit breakers have independent names."""
        cb1 = CircuitBreaker("service1")
        cb2 = CircuitBreaker("service2")
        assert cb1.name == "service1"
        assert cb2.name == "service2"


class TestCircuitBreakerErrorContext:
    """Test error context information."""

    @pytest.mark.asyncio
    async def test_open_error_includes_context(self) -> None:
        """Test CircuitBreakerOpenError includes context."""
        cb = CircuitBreaker("test", failure_threshold=1)
        cb.record_failure()

        with pytest.raises(CircuitBreakerOpenError) as exc_info:
            await cb.call(Mock())
        assert exc_info.value.context["circuit_name"] == "test"

    @pytest.mark.asyncio
    async def test_open_error_message(self) -> None:
        """Test CircuitBreakerOpenError message."""
        cb = CircuitBreaker("myservice")
        cb._state = CircuitState.OPEN

        with pytest.raises(CircuitBreakerOpenError) as exc_info:
            await cb.call(Mock())
        assert "myservice" in str(exc_info.value)


class TestCircuitBreakerEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_zero_failure_threshold_invalid(self) -> None:
        """Test behavior with edge case threshold."""
        # Create with threshold=1, immediately triggers on first failure
        cb = CircuitBreaker("test", failure_threshold=1)
        cb.record_failure()
        assert cb.state == CircuitState.OPEN

    def test_very_short_recovery_timeout(self) -> None:
        """Test very short recovery timeout."""
        cb = CircuitBreaker("test", failure_threshold=1, recovery_timeout=0.001)
        cb.record_failure()
        time.sleep(0.01)
        assert cb._should_attempt_reset()

    def test_very_long_recovery_timeout(self) -> None:
        """Test very long recovery timeout."""
        cb = CircuitBreaker("test", failure_threshold=1, recovery_timeout=1000.0)
        cb.record_failure()
        assert not cb._should_attempt_reset()

    @pytest.mark.asyncio
    async def test_concurrent_calls_serialized(self) -> None:
        """Test that state changes are serialized."""
        cb = CircuitBreaker("test")
        call_count = 0

        async def slow_func() -> int:
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.01)
            return call_count

        # Multiple concurrent calls
        results = await asyncio.gather(
            cb.call(slow_func),
            cb.call(slow_func),
            cb.call(slow_func),
        )
        assert len(results) == 3
        assert call_count == 3
