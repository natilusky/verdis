"""Hypothesis property tests for IdleGuard threshold logic."""

from __future__ import annotations

import asyncio

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from verdis.scheduler.idle import (
    CpuSnapshot,
    FakeIdleBackend,
    IdleGuard,
    IdleGuardConfig,
)

# ---------------------------------------------------------------------------
# Helpers — deterministic injectable callables
# ---------------------------------------------------------------------------


def _nominal_thermal() -> int:
    return 0


def _no_low_power() -> bool:
    return False


def _not_locked() -> bool:
    return False


def _locked() -> bool:
    return True


def _low_cpu() -> CpuSnapshot:
    """CPU well below any reasonable threshold."""
    return CpuSnapshot(per_core=(1.0,), max_core=1.0, avg_cpu=1.0)


def _high_cpu() -> CpuSnapshot:
    """CPU at 100% — always above threshold."""
    return CpuSnapshot(per_core=(100.0,), max_core=100.0, avg_cpu=100.0)


def _make_cpu_fn(avg: float) -> callable:
    """Return a CPU snapshot factory with a fixed avg/max value."""

    def _fn() -> CpuSnapshot:
        return CpuSnapshot(per_core=(avg,), max_core=avg, avg_cpu=avg)

    return _fn


# ---------------------------------------------------------------------------
# Idle threshold property tests
# ---------------------------------------------------------------------------


class TestIdleThresholdProperties:
    """Property: idle guard fires iff idle_seconds >= idle_timeout."""

    @given(
        idle_seconds=st.floats(min_value=0, max_value=86400),
        threshold=st.floats(min_value=0.01, max_value=86400),
    )
    @settings(max_examples=100)
    def test_idle_fires_iff_above_threshold(
        self,
        idle_seconds: float,
        threshold: float,
    ) -> None:
        backend = FakeIdleBackend(idle_seconds=idle_seconds)
        config = IdleGuardConfig(
            idle_timeout=threshold,
            cpu_threshold=100.0,  # never block on CPU
        )
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=_nominal_thermal,
            low_power_fn=_no_low_power,
            screen_lock_fn=_not_locked,
            cpu_fn=_low_cpu,
        )

        result = asyncio.run(guard.is_idle())

        if idle_seconds >= threshold:
            assert result is True, (
                f"Expected idle=True for {idle_seconds}s >= threshold={threshold}s"
            )
        else:
            assert result is False, (
                f"Expected idle=False for {idle_seconds}s < threshold={threshold}s"
            )

    @given(idle_seconds=st.floats(min_value=0, max_value=86400))
    @settings(max_examples=50)
    def test_screen_lock_overrides_idle_timeout(
        self,
        idle_seconds: float,
    ) -> None:
        """When screen is locked, user is considered inactive regardless of idle time."""
        backend = FakeIdleBackend(idle_seconds=idle_seconds)
        config = IdleGuardConfig(
            idle_timeout=99999.0,  # very high — would never fire on idle alone
            cpu_threshold=100.0,
        )
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=_nominal_thermal,
            low_power_fn=_no_low_power,
            screen_lock_fn=_locked,
            cpu_fn=_low_cpu,
        )

        result = asyncio.run(guard.is_idle())
        assert result is True, "Screen locked should always count as user-inactive"


# ---------------------------------------------------------------------------
# CPU threshold property tests
# ---------------------------------------------------------------------------


class TestCpuThresholdProperties:
    """Property: CPU check passes iff both avg and max are below threshold."""

    @given(
        cpu_value=st.floats(min_value=0, max_value=100),
        threshold=st.floats(min_value=0.01, max_value=100),
    )
    @settings(max_examples=100)
    def test_cpu_check_passes_iff_below_threshold(
        self,
        cpu_value: float,
        threshold: float,
    ) -> None:
        backend = FakeIdleBackend(idle_seconds=99999.0)  # always idle
        config = IdleGuardConfig(
            idle_timeout=1.0,
            cpu_threshold=threshold,
        )
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=_nominal_thermal,
            low_power_fn=_no_low_power,
            screen_lock_fn=_not_locked,
            cpu_fn=_make_cpu_fn(cpu_value),
        )

        result = asyncio.run(guard.is_idle())

        if cpu_value < threshold:
            assert result is True, f"Expected idle=True for cpu={cpu_value} < threshold={threshold}"
        else:
            assert result is False, (
                f"Expected idle=False for cpu={cpu_value} >= threshold={threshold}"
            )


# ---------------------------------------------------------------------------
# Thermal / low-power gate property tests
# ---------------------------------------------------------------------------


class TestThermalGateProperties:
    """Property: thermal state >= threshold blocks idle detection."""

    @given(
        thermal=st.integers(min_value=0, max_value=3),
        threshold=st.integers(min_value=0, max_value=3),
    )
    @settings(max_examples=50)
    def test_thermal_blocks_when_at_or_above_threshold(
        self,
        thermal: int,
        threshold: int,
    ) -> None:
        backend = FakeIdleBackend(idle_seconds=99999.0)
        config = IdleGuardConfig(
            idle_timeout=1.0,
            cpu_threshold=100.0,
            thermal_threshold=threshold,
        )
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=lambda: thermal,
            low_power_fn=_no_low_power,
            screen_lock_fn=_not_locked,
            cpu_fn=_low_cpu,
        )

        result = asyncio.run(guard.is_idle())

        if thermal >= threshold:
            assert result is False, f"thermal={thermal} >= threshold={threshold} should block"
        else:
            assert result is True

    @pytest.mark.parametrize("low_power", [True, False])
    def test_low_power_mode_blocks(self, low_power: bool) -> None:
        backend = FakeIdleBackend(idle_seconds=99999.0)
        config = IdleGuardConfig(idle_timeout=1.0, cpu_threshold=100.0)
        guard = IdleGuard(
            backend=backend,
            config=config,
            thermal_fn=_nominal_thermal,
            low_power_fn=lambda: low_power,
            screen_lock_fn=_not_locked,
            cpu_fn=_low_cpu,
        )

        result = asyncio.run(guard.is_idle())
        if low_power:
            assert result is False
        else:
            assert result is True
