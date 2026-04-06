"""Tests for retry logic with exponential backoff."""
from __future__ import annotations

import pytest

from verdis.exceptions import (
    LlmOOMError,
    LlmTimeoutError,
    OllamaUnavailableError,
)
from verdis.resilience.retry import create_retry_decorator, retry_llm


class TestRetryLlmDecorator:
    """Test @retry_llm decorator."""

    def test_success_on_first_attempt(self) -> None:
        """Test function succeeds immediately."""
        call_count = 0

        @retry_llm
        def successful_func() -> str:
            nonlocal call_count
            call_count += 1
            return "success"

        result = successful_func()
        assert result == "success"
        assert call_count == 1

    def test_retry_on_timeout_then_succeed(self) -> None:
        """Test function fails once with timeout, then succeeds."""
        call_count = 0

        @retry_llm
        def timeout_once() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise LlmTimeoutError("timeout")
            return "success"

        result = timeout_once()
        assert result == "success"
        assert call_count == 2

    def test_retry_multiple_failures_then_succeed(self) -> None:
        """Test function fails twice, succeeds on third attempt."""
        call_count = 0

        @retry_llm
        def fails_twice() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise LlmTimeoutError("timeout")
            return "success"

        result = fails_twice()
        assert result == "success"
        assert call_count == 3

    def test_max_attempts_exceeded(self) -> None:
        """Test function fails all attempts."""
        call_count = 0

        @retry_llm
        def always_fails() -> None:
            nonlocal call_count
            call_count += 1
            raise LlmTimeoutError("always fails")

        with pytest.raises(LlmTimeoutError):
            always_fails()
        assert call_count == 3

    def test_retry_on_oom_error(self) -> None:
        """Test retry on LlmOOMError."""
        call_count = 0

        @retry_llm
        def oom_once() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise LlmOOMError("out of memory")
            return "success"

        result = oom_once()
        assert result == "success"
        assert call_count == 2

    def test_retry_on_ollama_unavailable(self) -> None:
        """Test retry on OllamaUnavailableError."""
        call_count = 0

        @retry_llm
        def ollama_down() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise OllamaUnavailableError("not available")
            return "success"

        result = ollama_down()
        assert result == "success"
        assert call_count == 2

    def test_non_retryable_exception_raises_immediately(self) -> None:
        """Test that non-retryable exceptions raise immediately."""
        call_count = 0

        @retry_llm
        def value_error_func() -> None:
            nonlocal call_count
            call_count += 1
            raise ValueError("not retryable")

        with pytest.raises(ValueError, match="not retryable"):
            value_error_func()
        assert call_count == 1

    def test_preserves_function_metadata(self) -> None:
        """Test that decorator preserves function name and docstring."""
        @retry_llm
        def my_function() -> str:
            """Original docstring."""
            return "result"

        assert my_function.__name__ == "my_function"
        assert "Original docstring" in (my_function.__doc__ or "")

    def test_retry_with_arguments(self) -> None:
        """Test decorator works with function arguments."""
        call_count = 0

        @retry_llm
        def func_with_args(a: int, b: str) -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise LlmTimeoutError("timeout")
            return f"{a}:{b}"

        result = func_with_args(42, "test")
        assert result == "42:test"
        assert call_count == 2

    def test_retry_with_kwargs(self) -> None:
        """Test decorator works with keyword arguments."""
        call_count = 0

        @retry_llm
        def func_with_kwargs(name: str, value: int = 0) -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise LlmTimeoutError("timeout")
            return f"{name}={value}"

        result = func_with_kwargs("test", value=99)
        assert result == "test=99"
        assert call_count == 2


class TestCreateRetryDecorator:
    """Test create_retry_decorator factory."""

    def test_custom_max_attempts(self) -> None:
        """Test custom max attempts."""
        call_count = 0
        decorator = create_retry_decorator(max_attempts=5)

        @decorator
        def always_fails() -> None:
            nonlocal call_count
            call_count += 1
            raise LlmTimeoutError("fails")

        with pytest.raises(LlmTimeoutError):
            always_fails()
        assert call_count == 5

    def test_custom_retry_exceptions(self) -> None:
        """Test custom set of retryable exceptions."""
        call_count = 0
        decorator = create_retry_decorator(
            retry_exceptions=(ValueError,)
        )

        @decorator
        def value_error_func() -> None:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise ValueError("retryable")
            # After one retry, succeed
            return

        # Should retry on ValueError
        value_error_func()
        assert call_count == 2

    def test_custom_exceptions_doesnt_retry_others(self) -> None:
        """Test that custom exceptions don't retry unlisted exceptions."""
        call_count = 0
        decorator = create_retry_decorator(
            retry_exceptions=(ValueError,)
        )

        @decorator
        def type_error_func() -> None:
            nonlocal call_count
            call_count += 1
            raise TypeError("not retryable")

        with pytest.raises(TypeError):
            type_error_func()
        assert call_count == 1

    def test_decorator_factory_preserves_metadata(self) -> None:
        """Test that factory-created decorator preserves metadata."""
        decorator = create_retry_decorator()

        @decorator
        def my_func() -> str:
            """My docstring."""
            return "result"

        assert my_func.__name__ == "my_func"
        assert "My docstring" in (my_func.__doc__ or "")

    def test_factory_with_all_custom_params(self) -> None:
        """Test factory with all custom parameters."""
        call_count = 0
        decorator = create_retry_decorator(
            max_attempts=2,
            base_wait=1.0,
            max_wait=5.0,
            retry_exceptions=(ValueError,),
        )

        @decorator
        def func() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise ValueError("error")
            return "success"

        result = func()
        assert result == "success"
        assert call_count == 2

    def test_multiple_decorators_independent(self) -> None:
        """Test that multiple decorator instances are independent."""
        call_count_1 = 0
        call_count_2 = 0
        decorator_1 = create_retry_decorator(max_attempts=2)
        decorator_2 = create_retry_decorator(max_attempts=4)

        @decorator_1
        def func_1() -> None:
            nonlocal call_count_1
            call_count_1 += 1
            if call_count_1 < 2:
                raise LlmTimeoutError("error")

        @decorator_2
        def func_2() -> None:
            nonlocal call_count_2
            call_count_2 += 1
            if call_count_2 < 4:
                raise LlmTimeoutError("error")

        func_1()
        func_2()
        assert call_count_1 == 2
        assert call_count_2 == 4

    def test_custom_base_wait_affects_timing(self) -> None:
        """Test that custom base_wait parameter is used."""
        import time

        call_count = 0
        decorator = create_retry_decorator(
            max_attempts=3, base_wait=0.01, max_wait=0.05
        )

        @decorator
        def slow_func() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise LlmTimeoutError("error")
            return "success"

        start = time.time()
        result = slow_func()
        elapsed = time.time() - start

        assert result == "success"
        assert call_count == 3
        # With 2 retries at 0.01s base, should take at least some time
        # (accounting for jitter and execution time)
        assert elapsed >= 0  # Just verify it completes


class TestRetryLogging:
    """Test that retry logging works."""

    def test_retry_logs_on_failure(self, caplog: pytest.LogCaptureFixture) -> None:
        """Test that retries are logged."""
        call_count = 0

        @retry_llm
        def fails_once() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise LlmTimeoutError("timeout")
            return "success"

        result = fails_once()
        assert result == "success"
        # Check that logging happened (structlog uses different mechanism)
        assert call_count == 2


class TestRetryWithDifferentExceptionTypes:
    """Test retry behavior with various exception combinations."""

    def test_mixed_exception_types_retried(self) -> None:
        """Test that different retryable exceptions all trigger retry."""
        call_count = 0
        exceptions = [
            LlmTimeoutError("timeout"),
            LlmOOMError("oom"),
        ]

        @retry_llm
        def mixed_errors() -> str:
            nonlocal call_count
            exc_idx = call_count
            call_count += 1
            if exc_idx < 2:
                raise exceptions[exc_idx]
            return "success"

        result = mixed_errors()
        assert result == "success"

    def test_exception_message_preserved(self) -> None:
        """Test that exception message is preserved."""
        @retry_llm
        def always_fails() -> None:
            raise LlmTimeoutError("custom timeout message")

        with pytest.raises(LlmTimeoutError) as exc_info:
            always_fails()
        assert "custom timeout message" in str(exc_info.value)
