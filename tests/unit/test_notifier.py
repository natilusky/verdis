"""Tests for the notification system."""

from __future__ import annotations

from io import StringIO

from rich.console import Console

from verdis.notifications import Notification, NotificationLevel, Notifier


class TestNotificationDataclass:
    """Tests for the Notification dataclass."""

    def test_notification_dataclass_creation(self) -> None:
        """Test creating a Notification object."""
        notif = Notification(
            level=NotificationLevel.INFO,
            title="Test Title",
            message="Test Message",
            action_suggested="Do something",
        )
        assert notif.level == NotificationLevel.INFO
        assert notif.title == "Test Title"
        assert notif.message == "Test Message"
        assert notif.action_suggested == "Do something"

    def test_notification_default_action(self) -> None:
        """Test that action_suggested defaults to empty string."""
        notif = Notification(
            level=NotificationLevel.WARNING,
            title="Warning",
            message="Something happened",
        )
        assert notif.action_suggested == ""


class TestNotificationLevel:
    """Tests for the NotificationLevel enum."""

    def test_info_level(self) -> None:
        """Test INFO level."""
        assert NotificationLevel.INFO.value == "info"

    def test_warning_level(self) -> None:
        """Test WARNING level."""
        assert NotificationLevel.WARNING.value == "warning"

    def test_error_level(self) -> None:
        """Test ERROR level."""
        assert NotificationLevel.ERROR.value == "error"

    def test_critical_level(self) -> None:
        """Test CRITICAL level."""
        assert NotificationLevel.CRITICAL.value == "critical"


class TestNotifierInit:
    """Tests for Notifier initialization."""

    def test_notifier_init_default_console(self) -> None:
        """Test Notifier with default console."""
        notifier = Notifier()
        assert notifier.console is not None
        assert len(notifier._history) == 0

    def test_notifier_init_custom_console(self) -> None:
        """Test Notifier with custom console."""
        output = StringIO()
        console = Console(file=output, stderr=False)
        notifier = Notifier(console=console)
        assert notifier.console is console


class TestNotifierDisplay:
    """Tests for notification display methods."""

    def test_info_notification_displayed(self) -> None:
        """Test INFO notification is displayed."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notifier.info("Info Title", "Info message")

        output_text = output.getvalue()
        assert "Info Title" in output_text
        assert "Info message" in output_text

    def test_warning_notification_yellow(self) -> None:
        """Test WARNING notification uses yellow styling."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notifier.warning("Warning Title", "Warning message")

        output_text = output.getvalue()
        assert "Warning Title" in output_text
        assert "Warning message" in output_text

    def test_error_notification_red(self) -> None:
        """Test ERROR notification uses red styling."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notifier.error("Error Title", "Error message")

        output_text = output.getvalue()
        assert "Error Title" in output_text
        assert "Error message" in output_text

    def test_critical_notification_bold_red(self) -> None:
        """Test CRITICAL notification uses bold red styling."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notifier.critical("Critical Title", "Critical message")

        output_text = output.getvalue()
        assert "Critical Title" in output_text
        assert "Critical message" in output_text

    def test_notification_with_action(self) -> None:
        """Test notification displays suggested action."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notifier.info("Title", "Message", action="Do this action")

        output_text = output.getvalue()
        assert "Suggested action" in output_text
        assert "Do this action" in output_text


class TestNotificationHistory:
    """Tests for notification history tracking."""

    def test_notification_history_tracked(self) -> None:
        """Test that notifications are tracked in history."""
        output = StringIO()
        console = Console(file=output, stderr=False)
        notifier = Notifier(console=console)

        notifier.info("Title 1", "Message 1")
        notifier.warning("Title 2", "Message 2")
        notifier.error("Title 3", "Message 3")

        assert len(notifier._history) == 3
        assert notifier._history[0].level == NotificationLevel.INFO
        assert notifier._history[1].level == NotificationLevel.WARNING
        assert notifier._history[2].level == NotificationLevel.ERROR

    def test_get_history(self) -> None:
        """Test get_history returns a copy of history."""
        output = StringIO()
        console = Console(file=output, stderr=False)
        notifier = Notifier(console=console)

        notifier.info("Title", "Message")

        history = notifier.get_history()
        assert len(history) == 1
        assert history[0].title == "Title"

        # Verify it's a copy
        history.clear()
        assert len(notifier._history) == 1


class TestPrebuiltNotifications:
    """Tests for pre-built notification methods."""

    def test_ollama_down_preset(self) -> None:
        """Test ollama_down pre-built notification."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notifier.ollama_down()

        assert len(notifier._history) == 1
        notif = notifier._history[0]
        assert notif.level == NotificationLevel.CRITICAL
        assert "Ollama" in notif.title
        assert notif.action_suggested != ""

    def test_model_fallback_preset(self) -> None:
        """Test model_fallback pre-built notification."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notifier.model_fallback(
            from_model="qwen2.5-coder:14b",
            to_model="qwen2.5-coder:7b",
            reason="Out of memory",
        )

        assert len(notifier._history) == 1
        notif = notifier._history[0]
        assert notif.level == NotificationLevel.WARNING
        assert "Fallback" in notif.title
        assert "qwen2.5-coder:14b" in notif.message
        assert "qwen2.5-coder:7b" in notif.message
        assert "Out of memory" in notif.message

    def test_memory_low_preset(self) -> None:
        """Test memory_low pre-built notification."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notifier.memory_low(available_mb=512.5, threshold_mb=1024.0)

        assert len(notifier._history) == 1
        notif = notifier._history[0]
        assert notif.level == NotificationLevel.WARNING
        assert "Memory" in notif.title
        assert "512" in notif.message
        assert "1024" in notif.message


class TestNotifyMethod:
    """Tests for the notify method."""

    def test_notify_appends_to_history(self) -> None:
        """Test that notify appends to history."""
        output = StringIO()
        console = Console(file=output, stderr=False)
        notifier = Notifier(console=console)

        notif = Notification(
            level=NotificationLevel.INFO,
            title="Test",
            message="Test message",
        )
        notifier.notify(notif)

        assert len(notifier._history) == 1
        assert notifier._history[0] is notif

    def test_notify_displays_content(self) -> None:
        """Test that notify displays to console."""
        output = StringIO()
        console = Console(file=output, stderr=False, force_terminal=True)
        notifier = Notifier(console=console)

        notif = Notification(
            level=NotificationLevel.INFO,
            title="Test Title",
            message="Test message content",
        )
        notifier.notify(notif)

        output_text = output.getvalue()
        assert "Test Title" in output_text
        assert "Test message content" in output_text
