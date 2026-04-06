"""Tests for GracefulDegradation context reduction."""
from __future__ import annotations

import pytest

from verdis.resilience.degradation import GracefulDegradation


@pytest.fixture
def degradation():
    """Fixture for fresh degradation instance."""
    return GracefulDegradation()


class TestDegradationInitialization:
    """Tests for GracefulDegradation initialization."""

    def test_initial_level_is_zero(self, degradation):
        """Test degradation starts at level 0 (full context)."""
        assert degradation._current_level == 0

    def test_initial_ratio_is_full(self, degradation):
        """Test initial ratio is 1.0 (full context)."""
        assert degradation.current_ratio == 1.0

    def test_initial_should_not_fallback(self, degradation):
        """Test initially should not fallback to smaller model."""
        assert degradation.should_fallback_model() is False


class TestCurrentRatio:
    """Tests for GracefulDegradation.current_ratio property."""

    def test_ratio_at_level_0(self, degradation):
        """Test ratio at level 0 is 1.0."""
        assert degradation.current_ratio == 1.0

    def test_ratio_at_level_1(self, degradation):
        """Test ratio at level 1 is 0.5."""
        degradation._current_level = 1
        assert degradation.current_ratio == 0.5

    def test_ratio_at_level_2(self, degradation):
        """Test ratio at level 2 is 0.25."""
        degradation._current_level = 2
        assert degradation.current_ratio == 0.25

    def test_ratio_at_level_3(self, degradation):
        """Test ratio at level 3 is 0.0."""
        degradation._current_level = 3
        assert degradation.current_ratio == 0.0

    def test_ratio_beyond_max_level(self, degradation):
        """Test ratio beyond max level stays at 0.0."""
        degradation._current_level = 10
        assert degradation.current_ratio == 0.0


class TestReduceContext:
    """Tests for GracefulDegradation.reduce_context method."""

    def test_reduce_context_full_ratio(self, degradation):
        """Test reduce_context with 1.0 ratio returns all results."""
        results = [1, 2, 3, 4, 5]
        reduced = degradation.reduce_context(results, 1.0)
        assert reduced == results

    def test_reduce_context_half_ratio(self, degradation):
        """Test reduce_context with 0.5 ratio returns half."""
        results = list(range(10))
        reduced = degradation.reduce_context(results, 0.5)
        assert len(reduced) == 5
        assert reduced == list(range(5))

    def test_reduce_context_quarter_ratio(self, degradation):
        """Test reduce_context with 0.25 ratio returns quarter."""
        results = list(range(10))
        reduced = degradation.reduce_context(results, 0.25)
        assert len(reduced) == 2
        assert reduced == [0, 1]

    def test_reduce_context_zero_ratio(self, degradation):
        """Test reduce_context with 0.0 ratio returns empty list."""
        results = list(range(10))
        reduced = degradation.reduce_context(results, 0.0)
        assert reduced == []

    def test_reduce_context_keeps_first_results(self, degradation):
        """Test reduce_context keeps results from start."""
        results = ["a", "b", "c", "d", "e"]
        reduced = degradation.reduce_context(results, 0.5)
        assert reduced == ["a", "b"]

    def test_reduce_context_single_result(self, degradation):
        """Test reduce_context with single result."""
        results = [42]
        reduced = degradation.reduce_context(results, 0.5)
        # max(1, int(1 * 0.5)) = max(1, 0) = 1
        assert len(reduced) == 1

    def test_reduce_context_empty_list(self, degradation):
        """Test reduce_context with empty list."""
        results = []
        reduced = degradation.reduce_context(results, 0.5)
        assert reduced == []

    def test_reduce_context_high_ratio_raises(self, degradation):
        """Test reduce_context with ratio > 1.0 raises ValueError."""
        results = [1, 2, 3]
        with pytest.raises(ValueError, match="ratio must be between"):
            degradation.reduce_context(results, 1.5)

    def test_reduce_context_negative_ratio_raises(self, degradation):
        """Test reduce_context with negative ratio raises ValueError."""
        results = [1, 2, 3]
        with pytest.raises(ValueError, match="ratio must be between"):
            degradation.reduce_context(results, -0.5)


class TestAdvanceDegradation:
    """Tests for GracefulDegradation.advance_degradation method."""

    def test_advance_from_level_0(self, degradation):
        """Test advance moves from level 0 to 1."""
        new_ratio = degradation.advance_degradation()
        assert degradation._current_level == 1
        assert new_ratio == 0.5

    def test_advance_from_level_1(self, degradation):
        """Test advance moves from level 1 to 2."""
        degradation._current_level = 1
        new_ratio = degradation.advance_degradation()
        assert degradation._current_level == 2
        assert new_ratio == 0.25

    def test_advance_from_level_2(self, degradation):
        """Test advance moves from level 2 to 3."""
        degradation._current_level = 2
        new_ratio = degradation.advance_degradation()
        assert degradation._current_level == 3
        assert new_ratio == 0.0

    def test_advance_past_max_level(self, degradation):
        """Test advance past max level increments (signals exhaustion)."""
        degradation._current_level = 3
        new_ratio = degradation.advance_degradation()
        assert degradation._current_level == 4
        assert new_ratio == 0.0

    def test_advance_beyond_max(self, degradation):
        """Test advance beyond max level increments."""
        degradation._current_level = 10
        new_ratio = degradation.advance_degradation()
        assert degradation._current_level == 11
        assert new_ratio == 0.0

    def test_advance_returns_new_ratio(self, degradation):
        """Test advance returns the new ratio."""
        assert degradation.current_ratio == 1.0
        ratio = degradation.advance_degradation()
        assert ratio == 0.5
        assert ratio == degradation.current_ratio


class TestReset:
    """Tests for GracefulDegradation.reset method."""

    def test_reset_from_level_1(self, degradation):
        """Test reset returns to level 0."""
        degradation._current_level = 1
        degradation.reset()
        assert degradation._current_level == 0
        assert degradation.current_ratio == 1.0

    def test_reset_from_level_3(self, degradation):
        """Test reset from final level returns to 0."""
        degradation._current_level = 3
        degradation.reset()
        assert degradation._current_level == 0

    def test_reset_multiple_times(self, degradation):
        """Test reset can be called multiple times."""
        degradation._current_level = 2
        degradation.reset()
        assert degradation._current_level == 0
        degradation._current_level = 1
        degradation.reset()
        assert degradation._current_level == 0


class TestShouldFallbackModel:
    """Tests for GracefulDegradation.should_fallback_model method."""

    def test_should_not_fallback_at_level_0(self, degradation):
        """Test should not fallback at level 0 (full context)."""
        degradation._current_level = 0
        assert degradation.should_fallback_model() is False

    def test_should_not_fallback_at_level_1(self, degradation):
        """Test should not fallback at level 1 (50%)."""
        degradation._current_level = 1
        assert degradation.should_fallback_model() is False

    def test_should_not_fallback_at_level_2(self, degradation):
        """Test should not fallback at level 2 (25%)."""
        degradation._current_level = 2
        assert degradation.should_fallback_model() is False

    def test_should_not_fallback_at_level_3(self, degradation):
        """Test should NOT fallback at level 3 (code only, not yet exhausted)."""
        degradation._current_level = 3
        assert degradation.should_fallback_model() is False

    def test_should_fallback_at_level_4(self, degradation):
        """Test should fallback at level 4 (past all degradation levels)."""
        degradation._current_level = 4
        assert degradation.should_fallback_model() is True

    def test_should_fallback_beyond_max(self, degradation):
        """Test should fallback beyond max level."""
        degradation._current_level = 10
        assert degradation.should_fallback_model() is True


class TestDegradationSequence:
    """Tests for complete degradation sequences."""

    def test_full_degradation_sequence(self, degradation):
        """Test complete degradation from full to code-only."""
        # Start at full context
        assert degradation.current_ratio == 1.0
        assert degradation.should_fallback_model() is False

        # Degrade to 50%
        degradation.advance_degradation()
        assert degradation.current_ratio == 0.5
        assert degradation.should_fallback_model() is False

        # Degrade to 25%
        degradation.advance_degradation()
        assert degradation.current_ratio == 0.25
        assert degradation.should_fallback_model() is False

        # Degrade to 0% (code only, not yet exhausted)
        degradation.advance_degradation()
        assert degradation.current_ratio == 0.0
        assert degradation.should_fallback_model() is False

        # One more advance exhausts all levels → trigger fallback
        degradation.advance_degradation()
        assert degradation.should_fallback_model() is True

    def test_reduce_context_at_each_level(self, degradation):
        """Test reducing context at each degradation level."""
        results = list(range(100))

        # Full context
        reduced_0 = degradation.reduce_context(
            results, degradation.current_ratio
        )
        assert len(reduced_0) == 100

        # 50% context
        degradation.advance_degradation()
        reduced_1 = degradation.reduce_context(
            results, degradation.current_ratio
        )
        assert len(reduced_1) == 50

        # 25% context
        degradation.advance_degradation()
        reduced_2 = degradation.reduce_context(
            results, degradation.current_ratio
        )
        assert len(reduced_2) == 25

        # Code only
        degradation.advance_degradation()
        reduced_3 = degradation.reduce_context(
            results, degradation.current_ratio
        )
        assert len(reduced_3) == 0


class TestDegradationWithRealData:
    """Tests with realistic data structures."""

    def test_reduce_context_dict_results(self, degradation):
        """Test reduce_context with dict result objects."""
        results = [
            {"relevance": i, "text": f"result {i}"} for i in range(10)
        ]
        reduced = degradation.reduce_context(results, 0.5)
        assert len(reduced) == 5
        assert all(isinstance(r, dict) for r in reduced)

    def test_reduce_context_preserves_order(self, degradation):
        """Test reduce_context preserves result order."""
        results = [f"result-{i}" for i in range(20)]
        reduced = degradation.reduce_context(results, 0.25)
        for i, item in enumerate(reduced):
            assert item == results[i]


class TestDegradationRepr:
    """Tests for GracefulDegradation.__repr__ method."""

    def test_repr_at_level_0(self, degradation):
        """Test __repr__ at level 0."""
        repr_str = repr(degradation)
        assert "GracefulDegradation" in repr_str
        assert "level=0" in repr_str
        assert "ratio=1.0" in repr_str or "ratio=1" in repr_str

    def test_repr_at_level_2(self, degradation):
        """Test __repr__ at level 2."""
        degradation._current_level = 2
        repr_str = repr(degradation)
        assert "level=2" in repr_str
        assert "ratio=0.25" in repr_str

    def test_repr_shows_fallback_status(self, degradation):
        """Test __repr__ includes fallback status."""
        degradation._current_level = 4  # past all levels = exhausted
        repr_str = repr(degradation)
        assert "should_fallback=True" in repr_str


class TestDegradationIntegration:
    """Integration tests for degradation system."""

    def test_degradation_with_advance_and_reduce(self, degradation):
        """Test degradation workflow with advance and reduce."""
        results = list(range(100))

        # Start at full context
        reduced = degradation.reduce_context(
            results, degradation.current_ratio
        )
        assert len(reduced) == 100

        # Advance and reduce
        degradation.advance_degradation()
        reduced = degradation.reduce_context(
            results, degradation.current_ratio
        )
        assert len(reduced) == 50

        # Reset should go back to full
        degradation.reset()
        reduced = degradation.reduce_context(
            results, degradation.current_ratio
        )
        assert len(reduced) == 100

    def test_degradation_ratio_stable_beyond_max(self, degradation):
        """Test ratio stays 0.0 when advancing past max level."""
        degradation._current_level = 3
        before = degradation.current_ratio

        degradation.advance_degradation()
        after = degradation.current_ratio

        assert before == after == 0.0
        assert degradation._current_level == 4

    def test_degradation_levels_monotonic(self, degradation):
        """Test degradation levels are monotonically decreasing."""
        levels = []
        for _ in range(5):
            levels.append(degradation.current_ratio)
            degradation.advance_degradation()

        # Each level should be <= previous
        for i in range(1, len(levels)):
            assert levels[i] <= levels[i - 1]
