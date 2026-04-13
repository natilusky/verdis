# pyright: reportReturnType=false, reportArgumentType=false, reportOptionalMemberAccess=false, reportAttributeAccessIssue=false, reportGeneralTypeIssues=false, reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false, reportDeprecated=false
"""Resilient retry logic using Tenacity with exponential backoff."""

from __future__ import annotations

import asyncio
from functools import wraps
from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from collections.abc import Callable

from tenacity import (
    AsyncRetrying,
    RetryCallState,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from verdis.exceptions import (
    LlmOOMError,
    LlmTimeoutError,
    OllamaUnavailableError,
)

__all__ = ["create_retry_decorator", "retry_llm"]

logger = structlog.get_logger(__name__)

_RETRYABLE_EXCEPTIONS = (LlmTimeoutError, LlmOOMError, OllamaUnavailableError)


def _custom_before_sleep(retry_state: RetryCallState) -> None:
    """Log retry attempt with attempt number and wait time.

    Args:
        retry_state: Tenacity retry state object.
    """
    attempt_num = retry_state.attempt_number
    sleep_time = retry_state.next_action.sleep  # type: ignore[union-attr]
    last_exception = retry_state.outcome.exception() if retry_state.outcome else None

    logger.debug(
        "retry_attempt",
        attempt_num=attempt_num,
        sleep_seconds=sleep_time,
        exception_type=(type(last_exception).__name__ if last_exception else None),
        exception_msg=str(last_exception) if last_exception else None,
    )


def retry_llm[T](func: Callable[..., T]) -> Callable[..., T]:
    """Decorator for LLM operations with exponential backoff retry.

    Retries up to 3 times with exponential backoff (base=2s, max=8s)
    on LLM-specific exceptions: LlmTimeoutError, LlmOOMError,
    OllamaUnavailableError.

    Supports both async and sync functions. Async functions use
    AsyncRetrying for proper coroutine handling.

    Args:
        func: Async or sync function to decorate.

    Returns:
        Decorated function with automatic retry logic.
    """
    retry_kwargs: dict[str, Any] = {
        "stop": stop_after_attempt(3),
        "wait": wait_exponential(multiplier=1, min=2, max=8),
        "retry": retry_if_exception_type(_RETRYABLE_EXCEPTIONS),
        "before_sleep": _custom_before_sleep,
        "reraise": True,
    }

    if asyncio.iscoroutinefunction(func):

        @wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> T:
            async for attempt in AsyncRetrying(**retry_kwargs):
                with attempt:
                    return await func(*args, **kwargs)  # type: ignore[misc]
            msg = "Retry exhausted without result"
            raise RuntimeError(msg)  # pragma: no cover

        return async_wrapper  # type: ignore[return-value]

    @wraps(func)
    def sync_wrapper(*args: Any, **kwargs: Any) -> T:
        retryer = Retrying(**retry_kwargs)
        return retryer(func, *args, **kwargs)  # type: ignore[return-value]

    return sync_wrapper


def create_retry_decorator[T](
    max_attempts: int = 3,
    base_wait: float = 2.0,
    max_wait: float = 8.0,
    retry_exceptions: tuple[type[Exception], ...] = _RETRYABLE_EXCEPTIONS,
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Factory to create a configurable retry decorator.

    Supports both async and sync functions.

    Args:
        max_attempts: Maximum number of retry attempts.
        base_wait: Base wait time in seconds for exponential backoff.
        max_wait: Maximum wait time in seconds between retries.
        retry_exceptions: Tuple of exception types to retry on.

    Returns:
        A decorator function configured with specified parameters.
    """
    retry_kwargs: dict[str, Any] = {
        "stop": stop_after_attempt(max_attempts),
        "wait": wait_exponential(multiplier=1, min=base_wait, max=max_wait),
        "retry": retry_if_exception_type(retry_exceptions),
        "before_sleep": _custom_before_sleep,
        "reraise": True,
    }

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        if asyncio.iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> T:
                async for attempt in AsyncRetrying(**retry_kwargs):
                    with attempt:
                        return await func(*args, **kwargs)  # type: ignore[misc]
                msg = "Retry exhausted without result"
                raise RuntimeError(msg)  # pragma: no cover

            return async_wrapper  # type: ignore[return-value]

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> T:
            retryer = Retrying(**retry_kwargs)
            return retryer(func, *args, **kwargs)  # type: ignore[return-value]

        return sync_wrapper

    return decorator
