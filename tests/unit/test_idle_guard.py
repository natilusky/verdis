"""Tests for the IdleGuard idle-detection module."""

from __future__ import annotations

import sys

import pytest
from verdis.scheduler.idle import (
    CpuSnapshot,
    FakeIdleBackend,
    IdleGuard,
    IdleGuardConfig,
    MacOSIdleBackend,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _low_cpu() -> CpuSnapshot:
    return CpuSnapshot(per_core=(2.0, 3.0, 1.5), max_core=3.0, avg_cpu=2.17)


def _high_cpu() -> CpuSnapshot:
    return CpuSnapshot(per_core=(50.0, 60.0, 40.0), max_core=60.0, avg_cpu=50.0)


def _high_max_core_cpu() -> CpuSnapshot:
    """Average is low but one core spikes above threshold."""
    return CpuSnapshot(per_core=(1.0, 1.0, 25.0), max_core=25.0, avg_cpu=9.0)


def _make_guard(
    idle_seconds: float = 600.0,
    *,
    thermal: int = 0,
    low_power: bool = False,
    screen_locked: bool = False,
    cpu_fn: object | None = None,
    config: IdleGuardConfig | None = None,
) -> IdleGuard:
    """Build an ``IdleGuard`` fully wired with fakes/stubs."""
    return IdleGuard(
        backend=FakeIdleBackend(idle_seconds),
        config=config or IdleGuardConfig(),
        thermal_fn=lambda: thermal,
        low_power_fn=lambda: low_power,
        screen_lock_fn=lambda: screen_locked,
        cpu_fn=cpu_fn or _low_cpu,
    )


# ---------------------------------------------------------------------------
# FakeIdleBackend
# ---------------------------------------------------------------------------


class TestFakeIdleBackend:
    """Tests for the deterministic test double."""

    def test_default_is_zero(self) -> None:
        backend = FakeIdleBackend()
        assert backend.seconds_since_last_event() == 0.0

    def test_custom_value(self) -> None:
        backend = FakeIdleBackend(idle_seconds=123.4)
        assert backend.seconds_since_last_event() == 123.4

    def test_mutable_via_property(self) -> None:
        backend = FakeIdleBackend()
        backend.idle_seconds = 999.0
        assert backend.seconds_since_last_event() == 999.0


# ---------------------------------------------------------------------------
# MacOSIdleBackend (only on macOS)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS-only Quartz API")
class TestMacOSIdleBackend:
    """Smoke tests for the real Quartz backend."""

    def test_returns_non_negative_float(self) -> None:
        backend = MacOSIdleBackend()
        result = backend.seconds_since_last_event()
        assert isinstance(result, float)
        assert result >= 0.0


# ---------------------------------------------------------------------------
# CpuSnapshot
# ---------------------------------------------------------------------------


class TestCpuSnapshot:
    """Tests for the frozen CPU data class."""

    def test_fields(self) -> None:
        snap = CpuSnapshot(per_core=(10.0, 20.0), max_core=20.0, avg_cpu=15.0)
        assert snap.per_core == (10.0, 20.0)
        assert snap.max_core == 20.0
        assert snap.avg_cpu == 15.0

    def test_frozen(self) -> None:
        snap = _low_cpu()
        with pytest.raises(AttributeError):
            snap.avg_cpu = 99.0  # type: ignore[misc]


# ---------------------------------------------------------------------------
# IdleGuard.is_idle — happy path
# ---------------------------------------------------------------------------


class TestIdleGuardHappyPath:
    """Scenarios where is_idle should return True."""

    @pytest.mark.asyncio()
    async def test_idle_and_cpu_low(self) -> None:
        """User idle for > timeout, CPU low -> True."""
        guard = _make_guard(idle_seconds=600.0)
        assert await guard.is_idle() is True

    @pytest.mark.asyncio()
    async def test_screen_locked_counts_as_idle(self) -> None:
        """Screen locked overrides HID idle time -> True."""
        guard = _make_guard(idle_seconds=0.0, screen_locked=True)
        assert await guard.is_idle() is True

    @pytest.mark.asyncio()
    async def test_custom_idle_timeout(self) -> None:
        """Respect a non-default idle_timeout."""
        cfg = IdleGuardConfig(idle_timeout=60.0)
        guard = _make_guard(idle_seconds=61.0, config=cfg)
        assert await guard.is_idle() is True


# ---------------------------------------------------------------------------
# IdleGuard.is_idle — rejection cases
# ---------------------------------------------------------------------------


class TestIdleGuardBlocked:
    """Scenarios where is_idle should return False."""

    @pytest.mark.asyncio()
    async def test_user_active(self) -> None:
        """User active (idle_seconds < timeout) -> False."""
        guard = _make_guard(idle_seconds=10.0)
        assert await guard.is_idle() is False

    @pytest.mark.asyncio()
    async def test_cpu_busy_avg(self) -> None:
        """User idle but avg CPU above threshold -> False."""
        guard = _make_guard(idle_seconds=600.0, cpu_fn=_high_cpu)
        assert await guard.is_idle() is False

    @pytest.mark.asyncio()
    async def test_cpu_busy_max_core(self) -> None:
        """User idle but a single core above threshold -> False."""
        guard = _make_guard(idle_seconds=600.0, cpu_fn=_high_max_core_cpu)
        assert await guard.is_idle() is False

    @pytest.mark.asyncio()
    async def test_thermal_serious(self) -> None:
        """Thermal state Serious (2) blocks even if idle + CPU low."""
        guard = _make_guard(idle_seconds=600.0, thermal=2)
        assert await guard.is_idle() is False

    @pytest.mark.asyncio()
    async def test_thermal_critical(self) -> None:
        """Thermal state Critical (3) blocks."""
        guard = _make_guard(idle_seconds=600.0, thermal=3)
        assert await guard.is_idle() is False

    @pytest.mark.asyncio()
    async def test_low_power_mode(self) -> None:
        """Low power mode blocks."""
        guard = _make_guard(idle_seconds=600.0, low_power=True)
        assert await guard.is_idle() is False

    @pytest.mark.asyncio()
    async def test_thermal_fair_allowed(self) -> None:
        """Thermal state Fair (1) does NOT block."""
        guard = _make_guard(idle_seconds=600.0, thermal=1)
        assert await guard.is_idle() is True


# ---------------------------------------------------------------------------
# IdleGuard — edge cases
# ---------------------------------------------------------------------------


class TestIdleGuardEdgeCases:
    """Edge cases and boundary conditions."""

    @pytest.mark.asyncio()
    async def test_exact_idle_timeout_boundary(self) -> None:
        """Exactly at idle_timeout should count as idle (>=)."""
        cfg = IdleGuardConfig(idle_timeout=300.0)
        guard = _make_guard(idle_seconds=300.0, config=cfg)
        assert await guard.is_idle() is True

    @pytest.mark.asyncio()
    async def test_just_below_idle_timeout(self) -> None:
        """One second below idle_timeout -> not idle."""
        cfg = IdleGuardConfig(idle_timeout=300.0)
        guard = _make_guard(idle_seconds=299.0, config=cfg)
        assert await guard.is_idle() is False

    @pytest.mark.asyncio()
    async def test_custom_cpu_threshold(self) -> None:
        """Raise CPU threshold so normally-busy CPU passes."""
        cfg = IdleGuardConfig(cpu_threshold=70.0)
        guard = _make_guard(idle_seconds=600.0, cpu_fn=_high_cpu, config=cfg)
        assert await guard.is_idle() is True

    @pytest.mark.asyncio()
    async def test_custom_thermal_threshold(self) -> None:
        """Raise thermal threshold so Serious (2) is allowed."""
        cfg = IdleGuardConfig(thermal_threshold=3)
        guard = _make_guard(idle_seconds=600.0, thermal=2, config=cfg)
        assert await guard.is_idle() is True


# ---------------------------------------------------------------------------
# IdleGuardConfig defaults
# ---------------------------------------------------------------------------


class TestIdleGuardConfig:
    """Verify default configuration values."""

    def test_defaults(self) -> None:
        cfg = IdleGuardConfig()
        assert cfg.idle_timeout == 300.0
        assert cfg.cpu_threshold == 10.0
        assert cfg.poll_interval == 30.0
        assert cfg.thermal_threshold == 2
