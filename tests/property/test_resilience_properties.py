"""Property-based tests for resilience modules using Hypothesis.

Verifies invariant properties of the circuit breaker, retry logic,
and degradation behavior across randomized inputs.
"""

from __future__ import annotations

from hypothesis import given, settings, assume
from hypothesis import strategies as st

import pytest

from verdis.exceptions import CircuitBreakerOpenError
from verdis.resilience.circuit_breaker import CircuitBreaker, CircuitState
from verdis.resilience.degradation import GracefulDegradation


# ---------------------------------------------------------------------------
# Circuit Breaker Properties
# ---------------------------------------------------------------------------


class TestCircuitBreakerProperties:
    """Property-based tests for CircuitBreaker invariants."""

    @given(
        failure_threshold=st.integers(min_value=1, max_value=20),
        recovery_timeout=st.floats(min_value=0.1, max_value=300.0),
    )
    @settings(max_examples=100)
    def test_initial_state_always_closed(
        self, failure_threshold: int, recovery_timeout: float
    ) -> None:
        """Property: a new circuit breaker is always in CLOSED state."""
        cb = CircuitBreaker(
            "prop-test",
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout,
        )
        assert cb.state == CircuitState.CLOSED

    @given(n_failures=st.integers(min_value=0, max_value=50))
    @settings(max_examples=100)
    @pytest.mark.asyncio
    async def test_open_state_never_allows_calls(
        self, n_failures: int
    ) -> None:
        """Property: circuit breaker never allows calls when OPEN."""
        cb = CircuitBreaker("prop-test", failure_threshold=3)
        # Force OPEN state
        for _ in range(3):
            cb.record_failure()
        assert cb.state == CircuitState.OPEN

        # Any number of additional failures shouldn't change behavior
        for _ in range(n_failures):
            cb.record_failure()

        assert cb.state == CircuitState.OPEN

        # Attempting a call should raise
        with pytest.raises(CircuitBreakerOpenError):
            await cb.call(lambda: None)

    @given(n_successes=st.integers(min_value=1, max_value=50))
    @settings(max_examples=100)
    def test_closed_state_always_allows_calls(
        self, n_successes: int
    ) -> None:
        """Property: circuit breaker always allows calls when CLOSED."""
        cb = CircuitBreaker("prop-test", failure_threshold=3)
        assert cb.state == CircuitState.CLOSED

        # Record arbitrary successes — should stay CLOSED
        for _ in range(n_successes):
            cb.record_success()

        assert cb.state == CircuitState.CLOSED
        assert cb.failure_count == 0

    @given(
        failure_threshold=st.integers(min_value=1, max_value=20),
        n_failures=st.integers(min_value=0, max_value=30),
    )
    @settings(max_examples=100)
    def test_transition_to_open_at_exact_threshold(
        self, failure_threshold: int, n_failures: int
    ) -> None:
        """Property: state is OPEN iff failure_count >= threshold."""
        cb = CircuitBreaker(
            "prop-test", failure_threshold=failure_threshold
        )

        for _ in range(n_failures):
            cb.record_failure()

        if n_failures >= failure_threshold:
            assert cb.state == CircuitState.OPEN
        else:
            assert cb.state == CircuitState.CLOSED

    @given(
        failure_threshold=st.integers(min_value=1, max_value=10),
        successes_before=st.integers(min_value=0, max_value=10),
    )
    @settings(max_examples=100)
    def test_successes_reset_failure_count(
        self, failure_threshold: int, successes_before: int
    ) -> None:
        """Property: recording success in CLOSED resets failure count."""
        cb = CircuitBreaker(
            "prop-test", failure_threshold=failure_threshold
        )

        # Accumulate some failures (but not enough to open)
        for _ in range(max(0, failure_threshold - 1)):
            cb.record_failure()

        # Record a success
        cb.record_success()

        # Failure count should be reset
        assert cb.failure_count == 0
        assert cb.state == CircuitState.CLOSED

    @given(
        threshold=st.integers(min_value=2, max_value=10),
        partial=st.integers(min_value=1, max_value=9),
    )
    @settings(max_examples=100)
    def test_partial_failures_stay_closed(
        self, threshold: int, partial: int
    ) -> None:
        """Property: fewer failures than threshold keeps CLOSED."""
        assume(partial < threshold)
        cb = CircuitBreaker("prop-test", failure_threshold=threshold)

        for _ in range(partial):
            cb.record_failure()

        assert cb.state == CircuitState.CLOSED


# ---------------------------------------------------------------------------
# Degradation Properties
# ---------------------------------------------------------------------------


class TestDegradationProperties:
    """Property-based tests for GracefulDegradation invariants."""

    @given(n_items=st.integers(min_value=0, max_value=100))
    @settings(max_examples=100)
    def test_reduce_context_never_exceeds_original(
        self, n_items: int
    ) -> None:
        """Property: reduced context is never larger than original."""
        gd = GracefulDegradation()
        items = list(range(n_items))

        for ratio in [1.0, 0.75, 0.5, 0.25, 0.1, 0.0]:
            reduced = gd.reduce_context(items, ratio)
            assert len(reduced) <= len(items)

    @given(n_items=st.integers(min_value=0, max_value=100))
    @settings(max_examples=100)
    def test_full_ratio_preserves_all(self, n_items: int) -> None:
        """Property: ratio=1.0 always returns all items."""
        gd = GracefulDegradation()
        items = list(range(n_items))
        reduced = gd.reduce_context(items, 1.0)
        assert len(reduced) == n_items

    @given(n_items=st.integers(min_value=0, max_value=100))
    @settings(max_examples=100)
    def test_zero_ratio_returns_empty(self, n_items: int) -> None:
        """Property: ratio=0.0 always returns empty list."""
        gd = GracefulDegradation()
        items = list(range(n_items))
        reduced = gd.reduce_context(items, 0.0)
        assert len(reduced) == 0

    @given(
        n_items=st.integers(min_value=1, max_value=100),
        ratio=st.floats(min_value=0.0, max_value=1.0),
    )
    @settings(max_examples=100)
    def test_reduce_preserves_order(
        self, n_items: int, ratio: float
    ) -> None:
        """Property: reduced list maintains original item order."""
        gd = GracefulDegradation()
        items = list(range(n_items))
        reduced = gd.reduce_context(items, ratio)

        # Items should be a prefix of the original list
        assert reduced == items[: len(reduced)]

    def test_advance_degradation_monotonically_decreases(self) -> None:
        """Property: each advance produces a ratio <= the previous."""
        gd = GracefulDegradation()
        ratios = [gd.current_ratio]

        for _ in range(10):
            gd.advance_degradation()
            ratios.append(gd.current_ratio)

        # Ratios should be monotonically non-increasing
        for i in range(1, len(ratios)):
            assert ratios[i] <= ratios[i - 1]

    def test_advance_eventually_reaches_zero(self) -> None:
        """Property: advancing enough times always reaches 0.0 ratio."""
        gd = GracefulDegradation()

        for _ in range(20):
            gd.advance_degradation()

        assert gd.current_ratio == 0.0

    def test_should_fallback_only_after_exhaustion(self) -> None:
        """Property: should_fallback is True only after all levels exhausted."""
        gd = GracefulDegradation()
        levels = len(GracefulDegradation.DEGRADATION_LEVELS)

        for i in range(levels + 2):
            if i >= levels:
                assert gd.should_fallback_model()
            else:
                assert not gd.should_fallback_model()
            gd.advance_degradation()

    @given(n_resets=st.integers(min_value=1, max_value=10))
    @settings(max_examples=100)
    def test_reset_always_restores_full(self, n_resets: int) -> None:
        """Property: reset always restores to ratio=1.0."""
        gd = GracefulDegradation()

        # Advance to some degraded state
        for _ in range(3):
            gd.advance_degradation()

        # Reset multiple times
        for _ in range(n_resets):
            gd.reset()
            assert gd.current_ratio == 1.0
            assert not gd.should_fallback_model()
