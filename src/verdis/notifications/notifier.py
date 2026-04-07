# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnusedVariable=false
"""Rich-based console notification system for Verdis."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import StrEnum

import structlog
from rich.console import Console
from rich.panel import Panel

logger = structlog.get_logger(__name__)

MAX_NOTIFICATION_HISTORY = 1000

__all__ = ["Notification", "NotificationLevel", "Notifier"]


class NotificationLevel(StrEnum):
    """Notification severity levels."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class Notification:
    """Structured notification with level, title, message, and suggested action.

    Attributes:
        level: The severity level of the notification.
        title: Short title for the notification.
        message: Detailed message content.
        action_suggested: Optional suggested action for the user.
    """

    level: NotificationLevel
    title: str
    message: str
    action_suggested: str = ""


class Notifier:
    """Rich-based console notification system.

    Formats notifications with color-coded panels:
    - INFO: blue
    - WARNING: yellow
    - ERROR: red
    - CRITICAL: bold red with border

    Notifications are displayed to stderr and also logged via structlog.
    """

    def __init__(self, console: Console | None = None) -> None:
        """Initialize the Notifier.

        Args:
            console: Optional Rich console. If None, creates one with stderr.
        """
        self.console = console or Console(stderr=True)
        self._history: deque[Notification] = deque(maxlen=MAX_NOTIFICATION_HISTORY)

    def notify(self, notification: Notification) -> None:
        """Display a notification to the user.

        Args:
            notification: The Notification object to display.
        """
        self._history.append(notification)

        # Determine style and border based on level
        style_map = {
            NotificationLevel.INFO: ("blue", "rounded"),
            NotificationLevel.WARNING: ("yellow", "rounded"),
            NotificationLevel.ERROR: ("red", "rounded"),
            NotificationLevel.CRITICAL: ("bold red", "double"),
        }
        style, border = style_map[notification.level]

        # Build panel content
        content_lines = [notification.message]
        if notification.action_suggested:
            content_lines.append("")
            content_lines.append(f"[bold]Suggested action:[/bold] {notification.action_suggested}")

        content = "\n".join(content_lines)

        # Create and display panel
        panel = Panel(
            content,
            title=notification.title,
            style=style,
            border_style=style,
            expand=False,
        )
        try:
            self.console.print(panel)
        except Exception as e:
            logger.warning(
                "notification_print_failed",
                error=str(e),
                title=notification.title,
            )

        # Log the notification
        logger.info(
            "notification_displayed",
            level=notification.level.value,
            title=notification.title,
            action_suggested=notification.action_suggested,
        )

    def info(self, title: str, message: str, action: str = "") -> None:
        """Display an INFO notification.

        Args:
            title: Notification title.
            message: Notification message.
            action: Optional suggested action.
        """
        self.notify(
            Notification(
                level=NotificationLevel.INFO,
                title=title,
                message=message,
                action_suggested=action,
            )
        )

    def warning(self, title: str, message: str, action: str = "") -> None:
        """Display a WARNING notification.

        Args:
            title: Notification title.
            message: Notification message.
            action: Optional suggested action.
        """
        self.notify(
            Notification(
                level=NotificationLevel.WARNING,
                title=title,
                message=message,
                action_suggested=action,
            )
        )

    def error(self, title: str, message: str, action: str = "") -> None:
        """Display an ERROR notification.

        Args:
            title: Notification title.
            message: Notification message.
            action: Optional suggested action.
        """
        self.notify(
            Notification(
                level=NotificationLevel.ERROR,
                title=title,
                message=message,
                action_suggested=action,
            )
        )

    def critical(self, title: str, message: str, action: str = "") -> None:
        """Display a CRITICAL notification.

        Args:
            title: Notification title.
            message: Notification message.
            action: Optional suggested action.
        """
        self.notify(
            Notification(
                level=NotificationLevel.CRITICAL,
                title=title,
                message=message,
                action_suggested=action,
            )
        )

    def ollama_down(self) -> None:
        """Pre-built notification for Ollama being unavailable."""
        self.critical(
            "Ollama Service Unavailable",
            (
                "The Ollama service is not running or not reachable. "
                "Verdis requires Ollama to perform code analysis."
            ),
            "Start Ollama with: ollama serve",
        )

    def model_fallback(self, from_model: str, to_model: str, reason: str) -> None:
        """Pre-built notification for model fallback.

        Args:
            from_model: The model that failed.
            to_model: The fallback model being used.
            reason: Reason for the fallback.
        """
        self.warning(
            "Model Fallback in Progress",
            (
                f"Model '{from_model}' is unavailable. "
                f"Falling back to '{to_model}' for analysis.\n"
                f"Reason: {reason}"
            ),
            f"Consider updating or installing '{from_model}'",
        )

    def memory_low(self, available_mb: float, threshold_mb: float) -> None:
        """Pre-built notification for low memory.

        Args:
            available_mb: Available memory in MB.
            threshold_mb: Memory threshold in MB.
        """
        self.warning(
            "Low Available Memory",
            (
                f"Only {available_mb:.0f} MB of memory available "
                f"(threshold: {threshold_mb:.0f} MB). "
                "Analysis performance may be degraded."
            ),
            "Close other applications to free up memory",
        )

    def get_history(self) -> list[Notification]:
        """Get all notifications displayed during this session.

        Returns:
            List of Notification objects in display order.
        """
        return list(self._history)
