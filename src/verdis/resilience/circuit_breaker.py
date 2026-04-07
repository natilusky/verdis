# pyright: reportReturnType=false, reportArgumentType=false, reportOptionalMemberAccess=false, reportAttributeAccessIssue=false, reportGeneralTypeIssues=false, reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false, reportDeprecated=false
"""3-state circuit breaker for fault tolerance."""

from __future__ import annotations

import asyncio
import time
from enum import Enum, auto
from functools import wraps
from typing import TYPE_CHECKING, Any

import structlog

from verdis.exceptions import CircuitBreakerOpenError

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = ["CircuitBreaker", "CircuitState"]

logger = structlog.get_logger(__name__)


class CircuitState(Enum):
    """States for the circuit breaker."""

    CLOSED = auto()
    OPEN = auto()
    HALF_OPEN = auto()


class CircuitBreaker:
    """3-state circuit breaker: Closed → Open → HalfOpen → Closed/Open.

    The circuit breaker monitors for failures and stops requests when the
    failure rate exceeds a threshold, allowing time for recovery.

    States:
        CLOSED: Normal operation, requests pass through.
        OPEN: Too many failures, requests are rejected immediately.
        HALF_OPEN: Testing if service recovered, limited requests allowed.

    Attributes:
        name: Identifier for this circuit breaker.
        failure_threshold: Number of failures to trigger Open state.
        recovery_timeout: Seconds to wait in Open before trying HalfOpen.
        half_open_max_calls: Max calls allowed in HalfOpen state.
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 3,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 1,
    ) -> None:
        """Initialize the circuit breaker.

        Args:
            name: Identifier for logging and debugging.
            failure_threshold: Consecutive failures to open circuit.
            recovery_timeout: Seconds before attempting recovery.
            half_open_max_calls: Max concurrent calls in half-open state.

        Raises:
            ValueError: If parameters are out of valid range.
        """
        if failure_threshold < 1:
            msg = "failure_threshold must be >= 1"
            raise ValueError(msg)
        if recovery_timeout <= 0:
            msg = "recovery_timeout must be positive"
            raise ValueError(msg)
        if half_open_max_calls < 1:
            msg = "half_open_max_calls must be >= 1"
            raise ValueError(msg)

        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: float | None = None
        self._half_open_calls = 0
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        """Current circuit breaker state."""
        return self._state

    @property
    def failure_count(self) -> int:
        """Current failure count."""
        return self._failure_count

    @property
    def success_count(self) -> int:
        """Current success count (in half-open state)."""
        return self._success_count

    @property
    def last_failure_time(self) -> float | None:
        """Timestamp of last failure."""
        return self._last_failure_time

    def _should_attempt_reset(self) -> bool:
        """Check if recovery_timeout has elapsed since last failure.

        Returns:
            True if timeout has passed and reset should be attempted.
        """
        if self._last_failure_time is None:
            return False
        elapsed = time.time() - self._last_failure_time
        return elapsed >= self.recovery_timeout

    def _transition_to_open(self) -> None:
        """Transition from Closed to Open state."""
        self._state = CircuitState.OPEN
        self._last_failure_time = time.time()
        self._success_count = 0
        logger.info(
            "circuit_breaker_opened",
            name=self.name,
            failure_count=self._failure_count,
        )

    def _transition_to_half_open(self) -> None:
        """Transition from Open to HalfOpen state."""
        self._state = CircuitState.HALF_OPEN
        self._success_count = 0
        self._half_open_calls = 0
        logger.info("circuit_breaker_half_open", name=self.name)

    def _transition_to_closed(self) -> None:
        """Transition from HalfOpen or Open to Closed state."""
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._half_open_calls = 0
        self._last_failure_time = None
        logger.info("circuit_breaker_closed", name=self.name)

    def record_success(self) -> None:
        """Record a successful call and update state.

        If in HalfOpen state, records success and may close circuit.
        If in Closed state, resets failure count to prevent slow-drip
        failures from eventually tripping the breaker.
        """
        if self._state == CircuitState.HALF_OPEN:
            self._success_count += 1
            logger.debug(
                "circuit_breaker_half_open_success",
                name=self.name,
                success_count=self._success_count,
            )
            # Close after first success in half-open
            if self._success_count >= 1:
                self._transition_to_closed()
        elif self._state == CircuitState.CLOSED:
            self._failure_count = 0
            logger.debug("circuit_breaker_success", name=self.name)

    def record_failure(self) -> None:
        """Record a failure and update state.

        May transition Closed→Open or HalfOpen→Open based on
        failure_threshold and current state.
        """
        self._last_failure_time = time.time()

        if self._state == CircuitState.CLOSED:
            self._failure_count += 1
            logger.debug(
                "circuit_breaker_failure",
                name=self.name,
                failure_count=self._failure_count,
            )
            if self._failure_count >= self.failure_threshold:
                self._transition_to_open()

        elif self._state == CircuitState.HALF_OPEN:
            logger.debug("circuit_breaker_half_open_failure", name=self.name)
            self._transition_to_open()

    async def call[T](
        self,
        func: Callable[..., T],
        *args: Any,
        **kwargs: Any,
    ) -> T:
        """Execute a function through the circuit breaker.

        The lock is held during state checks AND result recording
        to prevent race conditions on counters.

        Args:
            func: Async callable to execute.
            *args: Positional arguments for func.
            **kwargs: Keyword arguments for func.

        Returns:
            Result from func.

        Raises:
            CircuitBreakerOpenError: If circuit is Open.
        """
        async with self._lock:
            # Check if we should transition from Open to HalfOpen
            if self._state == CircuitState.OPEN and self._should_attempt_reset():
                self._transition_to_half_open()

            # Reject if still Open
            if self._state == CircuitState.OPEN:
                logger.warning(
                    "circuit_breaker_rejected",
                    name=self.name,
                    state=self._state.name,
                )
                raise CircuitBreakerOpenError(
                    f"Circuit breaker '{self.name}' is open",
                    context={"circuit_name": self.name},
                )

            # Enforce half-open concurrency limit
            if self._state == CircuitState.HALF_OPEN:
                if self._half_open_calls >= self.half_open_max_calls:
                    logger.warning(
                        "circuit_breaker_half_open_max_calls_exceeded",
                        name=self.name,
                        current_calls=self._half_open_calls,
                        max_calls=self.half_open_max_calls,
                    )
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker '{self.name}' half-open max calls exceeded",
                        context={"circuit_name": self.name},
                    )
                self._half_open_calls += 1

        try:
            # Execute the function outside the lock
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                result = func(*args, **kwargs)
            # Record result under lock to prevent counter corruption
            async with self._lock:
                self.record_success()
            return result  # type: ignore[return-value]
        except Exception:
            async with self._lock:
                self.record_failure()
            raise

    def __call__[T](self, func: Callable[..., T]) -> Callable[..., T]:
        """Decorator usage for circuit breaker (async functions only).

        This project is async-first. Sync functions should not be
        decorated directly; wrap them in an async function first.

        Args:
            func: Async function to wrap.

        Returns:
            Decorated async function.

        Raises:
            TypeError: If func is not an async function.
        """
        if not asyncio.iscoroutinefunction(func):
            msg = (
                f"CircuitBreaker decorator requires async functions, "
                f"got sync function '{func.__name__}'. "
                "Wrap it in an async function first."
            )
            raise TypeError(msg)

        @wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> T:
            return await self.call(func, *args, **kwargs)

        return async_wrapper  # type: ignore[return-value]

    def __repr__(self) -> str:
        """Return detailed representation for debugging."""
        return (
            f"CircuitBreaker(name={self.name!r}, "
            f"state={self._state.name}, "
            f"failures={self._failure_count}, "
            f"successes={self._success_count})"
        )
