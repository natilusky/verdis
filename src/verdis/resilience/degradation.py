# pyright: reportReturnType=false, reportArgumentType=false, reportOptionalMemberAccess=false, reportAttributeAccessIssue=false, reportGeneralTypeIssues=false, reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false
"""Progressive context window reduction before model fallback."""

from __future__ import annotations

from typing import Any

import structlog

__all__ = ["GracefulDegradation"]

logger = structlog.get_logger(__name__)


class GracefulDegradation:
    """Progressive context window reduction before model fallback.

    Reduces search context in stages:
    1. 100% context (full search results + code)
    2. 50% context (drop oldest/lowest-relevance search results)
    3. 25% context (minimal search context, keep most recent)
    4. 0% context (code only, no search context)
    5. Fallback to smaller model (if all degradation exhausted)

    Attributes:
        DEGRADATION_LEVELS: List of context ratios in order.
    """

    DEGRADATION_LEVELS = [1.0, 0.5, 0.25, 0.0]

    def __init__(self) -> None:
        """Initialize graceful degradation at full context (level 0)."""
        self._current_level: int = 0

    @property
    def current_ratio(self) -> float:
        """Current context reduction ratio (1.0 = full, 0.0 = none).

        Returns:
            Float between 0.0 and 1.0.
        """
        if self._current_level >= len(self.DEGRADATION_LEVELS):
            return 0.0
        return self.DEGRADATION_LEVELS[self._current_level]

    def reduce_context(self, search_results: list[Any], ratio: float) -> list[Any]:
        """Reduce search context by ratio.

        Drops results from the end (lowest relevance) first.
        If ratio=0.5 and 10 results, keeps first 5 results.
        Uses int() truncation for the count (e.g., 3 * 0.5 = 1 kept).

        Args:
            search_results: List of search result objects.
            ratio: Fraction to keep (1.0 = all, 0.5 = half, 0.0 = none).
                Must be between 0.0 and 1.0 inclusive.

        Returns:
            Reduced list of search results.

        Raises:
            ValueError: If ratio is outside [0.0, 1.0].
        """
        if not 0.0 <= ratio <= 1.0:
            msg = f"ratio must be between 0.0 and 1.0, got {ratio}"
            raise ValueError(msg)

        if ratio >= 1.0:
            return search_results
        if ratio <= 0.0:
            return []

        count = max(1, int(len(search_results) * ratio))
        reduced = search_results[:count]

        logger.debug(
            "degradation_reduce_context",
            original_count=len(search_results),
            reduced_count=len(reduced),
            ratio=ratio,
        )

        return reduced

    def advance_degradation(self) -> float:
        """Move to next degradation level.

        Advances the current level and returns the new context ratio.
        When all levels are exhausted (past the last level),
        should_fallback_model() will return True.

        Returns:
            New context reduction ratio (0.0-1.0).
        """
        self._current_level += 1

        new_ratio = self.current_ratio

        logger.info(
            "degradation_advanced",
            level=self._current_level,
            ratio=new_ratio,
            exhausted=self.should_fallback_model(),
        )

        return new_ratio

    def reset(self) -> None:
        """Reset to full context (level 0)."""
        self._current_level = 0
        logger.debug("degradation_reset")

    def should_fallback_model(self) -> bool:
        """Return True if all degradation levels are exhausted.

        This is True when advance_degradation() has been called past
        the last level (0.0 ratio). At level 3 (ratio=0.0), degradation
        is at its worst but not yet exhausted — one more advance
        triggers model fallback.

        Returns:
            True if current level exceeds available degradation levels.
        """
        return self._current_level >= len(self.DEGRADATION_LEVELS)

    def __repr__(self) -> str:
        """Return detailed representation for debugging."""
        return (
            f"GracefulDegradation(level={self._current_level}, "
            f"ratio={self.current_ratio}, "
            f"should_fallback={self.should_fallback_model()})"
        )
