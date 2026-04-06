"""System memory monitoring for preemptive model fallback."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import psutil
import structlog

__all__ = ["MemoryMonitor", "MemoryStatus"]

logger = structlog.get_logger(__name__)

MIN_AVAILABLE_MEMORY_MB = 2048.0  # 2GB threshold
MEMORY_CHECK_INTERVAL = 10.0  # seconds between checks


@dataclass
class MemoryStatus:
    """Current system memory status.

    Attributes:
        available_mb: Available memory in MB.
        total_mb: Total system memory in MB.
        percent_used: Percentage of memory in use (0-100).
        is_low: True if available memory is below threshold.
    """

    available_mb: float
    total_mb: float
    percent_used: float
    is_low: bool


class MemoryMonitor:
    """System memory monitoring for preemptive model fallback.

    Checks available system memory before LLM generation.
    If below threshold, recommends switching to a smaller model.
    Caches results to avoid excessive system calls.
    """

    def __init__(
        self, min_available_mb: float = MIN_AVAILABLE_MEMORY_MB
    ) -> None:
        """Initialize the memory monitor.

        Args:
            min_available_mb: Minimum available memory in MB before
                switching to smaller model (default: 2GB).
        """
        self.min_available_mb = min_available_mb
        self._last_check_time: float = 0.0
        self._last_available_mb: float = 0.0
        self._last_status: MemoryStatus | None = None
        self._lock = threading.Lock()

    def check_memory(self) -> MemoryStatus:
        """Check current system memory (thread-safe).

        Uses cached result if checked within MEMORY_CHECK_INTERVAL
        seconds to avoid excessive system calls.

        Returns:
            MemoryStatus with available_mb, total_mb, percent_used,
            is_low.
        """
        with self._lock:
            current_time = time.time()
            elapsed = current_time - self._last_check_time

            # Return cached result if fresh
            if elapsed < MEMORY_CHECK_INTERVAL and self._last_status:
                return self._last_status

            # Get fresh memory stats
            memory = psutil.virtual_memory()
            available_mb = memory.available / (1024 * 1024)
            total_mb = memory.total / (1024 * 1024)
            percent_used = memory.percent

            is_low = available_mb < self.min_available_mb

            status = MemoryStatus(
                available_mb=available_mb,
                total_mb=total_mb,
                percent_used=percent_used,
                is_low=is_low,
            )

            # Cache result
            self._last_check_time = current_time
            self._last_available_mb = available_mb
            self._last_status = status

        if is_low:
            logger.warning(
                "memory_low",
                available_mb=round(available_mb, 2),
                min_mb=self.min_available_mb,
                percent_used=round(percent_used, 2),
            )

        return status

    def should_use_smaller_model(self) -> bool:
        """Return True if available memory is below threshold.

        Returns:
            True if memory is critically low.
        """
        status = self.check_memory()
        return status.is_low

    def get_memory_stats(self) -> dict[str, float]:
        """Return memory stats for structured logging.

        Returns:
            Dict with available_mb, total_mb, percent_used keys.
        """
        status = self.check_memory()
        return {
            "available_mb": round(status.available_mb, 2),
            "total_mb": round(status.total_mb, 2),
            "percent_used": round(status.percent_used, 2),
        }

    def __repr__(self) -> str:
        """Return detailed representation for debugging."""
        status = self._last_status or self.check_memory()
        return (
            f"MemoryMonitor(min={self.min_available_mb}MB, "
            f"available={status.available_mb:.0f}MB, "
            f"is_low={status.is_low})"
        )
