"""Tests for MemoryMonitor system memory tracking."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from verdis.resilience.memory import MemoryMonitor, MemoryStatus


@pytest.fixture
def monitor():
    """Fixture for default memory monitor."""
    return MemoryMonitor()


@pytest.fixture
def custom_monitor():
    """Fixture for custom threshold monitor."""
    return MemoryMonitor(min_available_mb=4096)


class TestMemoryStatus:
    """Tests for MemoryStatus dataclass."""

    def test_memory_status_creation(self):
        """Test creating MemoryStatus."""
        status = MemoryStatus(
            available_mb=2048.5,
            total_mb=16384.0,
            percent_used=87.5,
            is_low=False,
        )
        assert status.available_mb == 2048.5
        assert status.total_mb == 16384.0
        assert status.percent_used == 87.5
        assert status.is_low is False

    def test_memory_status_low_flag(self):
        """Test MemoryStatus low flag."""
        low_status = MemoryStatus(
            available_mb=512.0,
            total_mb=16384.0,
            percent_used=96.0,
            is_low=True,
        )
        assert low_status.is_low is True

        ok_status = MemoryStatus(
            available_mb=8192.0,
            total_mb=16384.0,
            percent_used=50.0,
            is_low=False,
        )
        assert ok_status.is_low is False


class TestMemoryMonitorInitialization:
    """Tests for MemoryMonitor initialization."""

    def test_default_monitor_threshold(self, monitor):
        """Test default monitor uses 2GB threshold."""
        assert monitor.min_available_mb == 2048

    def test_custom_monitor_threshold(self, custom_monitor):
        """Test custom monitor respects threshold."""
        assert custom_monitor.min_available_mb == 4096

    def test_monitor_initial_state(self, monitor):
        """Test monitor initial state."""
        assert monitor._last_check_time == 0.0
        assert monitor._last_available_mb == 0.0
        assert monitor._last_status is None


class TestCheckMemory:
    """Tests for MemoryMonitor.check_memory method."""

    def test_check_memory_returns_status(self, monitor):
        """Test check_memory returns MemoryStatus."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=4 * 1024 * 1024 * 1024,  # 4GB
                total=16 * 1024 * 1024 * 1024,  # 16GB
                percent=75.0,
            )

            status = monitor.check_memory()
            assert isinstance(status, MemoryStatus)
            assert status.available_mb > 0
            assert status.total_mb > 0

    def test_check_memory_caches_result(self, monitor):
        """Test check_memory caches result within interval."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=4 * 1024 * 1024 * 1024,
                total=16 * 1024 * 1024 * 1024,
                percent=75.0,
            )

            status1 = monitor.check_memory()
            status2 = monitor.check_memory()

            # Should be same object (cached)
            assert status1 is status2
            # psutil.virtual_memory called only once
            assert mock_vm.call_count == 1

    def test_check_memory_refreshes_after_interval(self, monitor):
        """Test check_memory refreshes after interval."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=4 * 1024 * 1024 * 1024,
                total=16 * 1024 * 1024 * 1024,
                percent=75.0,
            )

            monitor.check_memory()

            # Simulate time passing beyond cache interval
            monitor._last_check_time = 0.0

            monitor.check_memory()

            # Should have called psutil twice
            assert mock_vm.call_count == 2

    def test_check_memory_low_available(self, monitor):
        """Test check_memory detects low available memory."""
        with patch("psutil.virtual_memory") as mock_vm:
            # Less than 2GB available
            mock_vm.return_value = MagicMock(
                available=1024 * 1024 * 1024,  # 1GB
                total=16 * 1024 * 1024 * 1024,
                percent=93.75,
            )

            status = monitor.check_memory()
            assert status.is_low is True
            assert status.available_mb < monitor.min_available_mb

    def test_check_memory_adequate_available(self, monitor):
        """Test check_memory when memory is adequate."""
        with patch("psutil.virtual_memory") as mock_vm:
            # More than 2GB available
            mock_vm.return_value = MagicMock(
                available=8 * 1024 * 1024 * 1024,  # 8GB
                total=16 * 1024 * 1024 * 1024,
                percent=50.0,
            )

            status = monitor.check_memory()
            assert status.is_low is False
            assert status.available_mb >= monitor.min_available_mb

    def test_check_memory_exact_threshold(self, monitor):
        """Test check_memory at exact threshold."""
        with patch("psutil.virtual_memory") as mock_vm:
            # Exactly at threshold
            mock_vm.return_value = MagicMock(
                available=2048 * 1024 * 1024,  # Exactly 2GB
                total=16 * 1024 * 1024 * 1024,
                percent=87.5,
            )

            status = monitor.check_memory()
            # At threshold should be OK (not low)
            assert status.is_low is False


class TestShouldUseSmallerModel:
    """Tests for MemoryMonitor.should_use_smaller_model method."""

    def test_should_use_smaller_model_when_low(self, monitor):
        """Test should_use_smaller_model when memory is low."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=512 * 1024 * 1024,  # 512MB
                total=16 * 1024 * 1024 * 1024,
                percent=96.0,
            )

            assert monitor.should_use_smaller_model() is True

    def test_should_not_use_smaller_model_when_ok(self, monitor):
        """Test should_use_smaller_model when memory is OK."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=8 * 1024 * 1024 * 1024,  # 8GB
                total=16 * 1024 * 1024 * 1024,
                percent=50.0,
            )

            assert monitor.should_use_smaller_model() is False

    def test_should_use_smaller_model_custom_threshold(self, custom_monitor):
        """Test should_use_smaller_model with custom threshold."""
        with patch("psutil.virtual_memory") as mock_vm:
            # 2GB available, but custom threshold is 4GB
            mock_vm.return_value = MagicMock(
                available=2 * 1024 * 1024 * 1024,
                total=16 * 1024 * 1024 * 1024,
                percent=87.5,
            )

            assert custom_monitor.should_use_smaller_model() is True


class TestGetMemoryStats:
    """Tests for MemoryMonitor.get_memory_stats method."""

    def test_get_memory_stats_format(self, monitor):
        """Test get_memory_stats returns properly formatted dict."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=4 * 1024 * 1024 * 1024,
                total=16 * 1024 * 1024 * 1024,
                percent=75.0,
            )

            stats = monitor.get_memory_stats()

            assert isinstance(stats, dict)
            assert "available_mb" in stats
            assert "total_mb" in stats
            assert "percent_used" in stats
            assert isinstance(stats["available_mb"], float)
            assert isinstance(stats["total_mb"], float)
            assert isinstance(stats["percent_used"], float)

    def test_get_memory_stats_values(self, monitor):
        """Test get_memory_stats returns correct values."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=4 * 1024 * 1024 * 1024,  # 4GB
                total=16 * 1024 * 1024 * 1024,  # 16GB
                percent=75.0,
            )

            stats = monitor.get_memory_stats()

            assert stats["available_mb"] == pytest.approx(4096.0, abs=1.0)
            assert stats["total_mb"] == pytest.approx(16384.0, abs=1.0)
            assert stats["percent_used"] == pytest.approx(75.0, abs=0.1)

    def test_get_memory_stats_rounded(self, monitor):
        """Test get_memory_stats values are rounded."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=4123.456789 * 1024 * 1024,
                total=16384 * 1024 * 1024,
                percent=75.123456,
            )

            stats = monitor.get_memory_stats()

            # Check values are rounded to 2 decimal places
            assert stats["available_mb"] == round(
                stats["available_mb"], 2
            )
            assert stats["total_mb"] == round(stats["total_mb"], 2)
            assert stats["percent_used"] == round(
                stats["percent_used"], 2
            )


class TestMemoryMonitorRepr:
    """Tests for MemoryMonitor.__repr__ method."""

    def test_repr_format(self, monitor):
        """Test __repr__ contains expected info."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=4 * 1024 * 1024 * 1024,
                total=16 * 1024 * 1024 * 1024,
                percent=75.0,
            )

            repr_str = repr(monitor)

            assert "MemoryMonitor" in repr_str
            assert "2048" in repr_str  # threshold
            assert "4096" in repr_str  # available_mb
            assert "is_low" in repr_str


class TestMemoryMonitorIntegration:
    """Integration tests for memory monitoring."""

    def test_multiple_checks_with_cache(self, monitor):
        """Test multiple checks respect caching."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=4 * 1024 * 1024 * 1024,
                total=16 * 1024 * 1024 * 1024,
                percent=75.0,
            )

            # Multiple calls within interval
            for _ in range(5):
                monitor.check_memory()

            # Should call psutil only once (due to caching)
            assert mock_vm.call_count == 1

    def test_monitor_state_updates_on_refresh(self, monitor):
        """Test monitor state updates when cache expires."""
        with patch("psutil.virtual_memory") as mock_vm:
            # First call
            mock_vm.return_value = MagicMock(
                available=4 * 1024 * 1024 * 1024,
                total=16 * 1024 * 1024 * 1024,
                percent=75.0,
            )
            status1 = monitor.check_memory()

            # Expire cache and make second call
            monitor._last_check_time = 0.0
            mock_vm.return_value = MagicMock(
                available=8 * 1024 * 1024 * 1024,
                total=16 * 1024 * 1024 * 1024,
                percent=50.0,
            )
            status2 = monitor.check_memory()

            # Values should be different
            assert status1.available_mb != status2.available_mb

    def test_should_use_smaller_model_consistency(self, monitor):
        """Test should_use_smaller_model is consistent with check_memory."""
        with patch("psutil.virtual_memory") as mock_vm:
            mock_vm.return_value = MagicMock(
                available=1 * 1024 * 1024 * 1024,  # 1GB (low)
                total=16 * 1024 * 1024 * 1024,
                percent=93.75,
            )

            status = monitor.check_memory()
            should_fallback = monitor.should_use_smaller_model()

            assert status.is_low is True
            assert should_fallback is True
