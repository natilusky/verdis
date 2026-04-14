# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportAttributeAccessIssue=false, reportMissingImports=false
"""Idle detection for macOS — gates background analysis on user inactivity.

Combines HID idle time (Quartz), CPU load (psutil), thermal state, and
screen-lock detection to decide whether the machine is available for
heavyweight LLM inference.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import psutil
import structlog

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Idle backend protocol + implementations
# ---------------------------------------------------------------------------


@runtime_checkable
class IdleBackend(Protocol):
    """Protocol for querying seconds since last user input event."""

    def seconds_since_last_event(self) -> float:
        """Return seconds elapsed since the last HID (keyboard/mouse) event."""
        ...  # pragma: no cover


class MacOSIdleBackend:
    """macOS Quartz-based idle detector (requires pyobjc-framework-Quartz)."""

    def seconds_since_last_event(self) -> float:
        """Return seconds since the last combined-session input event."""
        from Quartz import (
            CGEventSourceSecondsSinceLastEventType,
            kCGAnyInputEventType,
            kCGEventSourceStateCombinedSessionState,
        )

        return float(
            CGEventSourceSecondsSinceLastEventType(
                kCGEventSourceStateCombinedSessionState,
                kCGAnyInputEventType,
            )
        )


class FakeIdleBackend:
    """Deterministic idle backend for testing.

    Args:
        idle_seconds: The fixed value returned by ``seconds_since_last_event``.
    """

    def __init__(self, idle_seconds: float = 0.0) -> None:
        self._idle_seconds = idle_seconds

    @property
    def idle_seconds(self) -> float:
        return self._idle_seconds

    @idle_seconds.setter
    def idle_seconds(self, value: float) -> None:
        self._idle_seconds = value

    def seconds_since_last_event(self) -> float:
        return self._idle_seconds


# ---------------------------------------------------------------------------
# Thermal / low-power helpers
# ---------------------------------------------------------------------------


def get_thermal_state() -> int:
    """Return the current macOS thermal state (0-3).

    0 = Nominal, 1 = Fair, 2 = Serious, 3 = Critical.
    Falls back to 0 (Nominal) when AppKit is unavailable.
    """
    try:
        from Foundation import NSProcessInfo

        return int(NSProcessInfo.processInfo().thermalState())
    except Exception:
        logger.debug("thermal_state_unavailable", fallback=0)
        return 0


def is_low_power_mode() -> bool:
    """Return ``True`` when macOS Low Power Mode is active.

    Falls back to ``False`` when AppKit is unavailable.
    """
    try:
        from Foundation import NSProcessInfo

        return bool(NSProcessInfo.processInfo().isLowPowerModeEnabled())
    except Exception:
        logger.debug("low_power_mode_unavailable", fallback=False)
        return False


def is_screen_locked() -> bool:
    """Detect whether the screen is currently locked.

    Uses the CGSession dictionary via Quartz. Falls back to ``False``
    when the framework is unavailable.
    """
    try:
        from Quartz import CGSessionCopyCurrentDictionary

        session = CGSessionCopyCurrentDictionary()
        if session is None:
            return False
        return bool(session.get("CGSSessionScreenIsLocked", False))
    except Exception:
        logger.debug("screen_lock_detection_unavailable", fallback=False)
        return False


# ---------------------------------------------------------------------------
# CPU check
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CpuSnapshot:
    """Point-in-time CPU utilisation snapshot."""

    per_core: tuple[float, ...]
    max_core: float
    avg_cpu: float


def get_cpu_snapshot(interval: float = 0.5) -> CpuSnapshot:
    """Sample per-core CPU usage and derive max/avg.

    Args:
        interval: Sampling window in seconds passed to ``psutil.cpu_percent``.
    """
    per_core = tuple(psutil.cpu_percent(interval=interval, percpu=True))
    return CpuSnapshot(
        per_core=per_core,
        max_core=max(per_core) if per_core else 0.0,
        avg_cpu=sum(per_core) / len(per_core) if per_core else 0.0,
    )


# ---------------------------------------------------------------------------
# Type aliases for injectable callables
# ---------------------------------------------------------------------------

_ThermalFn = Callable[[], int]
_LowPowerFn = Callable[[], bool]
_ScreenLockFn = Callable[[], bool]
_CpuFn = Callable[[], CpuSnapshot]


# ---------------------------------------------------------------------------
# IdleGuard — the main gate
# ---------------------------------------------------------------------------


@dataclass
class IdleGuardConfig:
    """Tuneable thresholds for :class:`IdleGuard`.

    Attributes:
        idle_timeout: Seconds of HID inactivity required (default 300).
        cpu_threshold: Max allowed average CPU % (default 10).
        poll_interval: Seconds between ``is_idle`` evaluations (default 30).
        thermal_threshold: Thermal state at which analysis is blocked (default 2).
    """

    idle_timeout: float = 300.0
    cpu_threshold: float = 10.0
    poll_interval: float = 30.0
    thermal_threshold: int = 2


@dataclass
class IdleGuard:
    """Combines idle time, CPU, thermal, and screen-lock checks.

    Usage::

        guard = IdleGuard(backend=MacOSIdleBackend())
        if await guard.is_idle():
            run_analysis()

    Args:
        backend: An :class:`IdleBackend` implementation.
        config: Threshold configuration.
        thermal_fn: Callable returning the thermal state (injectable for tests).
        low_power_fn: Callable returning low-power-mode flag.
        screen_lock_fn: Callable returning screen-lock state.
        cpu_fn: Callable returning a :class:`CpuSnapshot`.
    """

    backend: IdleBackend
    config: IdleGuardConfig = field(default_factory=IdleGuardConfig)
    thermal_fn: _ThermalFn = field(default=get_thermal_state)
    low_power_fn: _LowPowerFn = field(default=is_low_power_mode)
    screen_lock_fn: _ScreenLockFn = field(default=is_screen_locked)
    cpu_fn: _CpuFn = field(default=get_cpu_snapshot)

    async def is_idle(self) -> bool:
        """Return ``True`` when the machine is idle enough for analysis.

        Decision logic:
        1. Block when thermal state >= threshold or low-power mode is on.
        2. Treat a locked screen as *idle* (user away).
        3. Both user inactivity AND low CPU must be satisfied.
        """
        # --- thermal / power gate ---
        thermal = self.thermal_fn()
        if thermal >= self.config.thermal_threshold:
            logger.info(
                "idle_blocked_thermal",
                thermal_state=thermal,
                threshold=self.config.thermal_threshold,
            )
            return False

        if self.low_power_fn():
            logger.info("idle_blocked_low_power")
            return False

        # --- user inactivity ---
        idle_secs = self.backend.seconds_since_last_event()
        screen_locked = self.screen_lock_fn()

        user_inactive = screen_locked or (idle_secs >= self.config.idle_timeout)

        if not user_inactive:
            logger.debug(
                "idle_user_active",
                idle_seconds=idle_secs,
                screen_locked=screen_locked,
                timeout=self.config.idle_timeout,
            )
            return False

        # --- CPU gate (run in executor to avoid blocking the event loop) ---
        loop = asyncio.get_running_loop()
        cpu = await loop.run_in_executor(None, self.cpu_fn)

        cpu_low = cpu.max_core < self.config.cpu_threshold and (
            cpu.avg_cpu < self.config.cpu_threshold
        )

        if not cpu_low:
            logger.debug(
                "idle_cpu_busy",
                max_core=cpu.max_core,
                avg_cpu=cpu.avg_cpu,
                threshold=self.config.cpu_threshold,
            )
            return False

        logger.info(
            "idle_guard_passed",
            idle_seconds=idle_secs,
            screen_locked=screen_locked,
            avg_cpu=cpu.avg_cpu,
            max_core=cpu.max_core,
            thermal=thermal,
        )
        return True
