"""macOS native notification delivery via osascript."""

from __future__ import annotations

import subprocess

import structlog

from verdis.config.settings import VerdisConfig

logger = structlog.get_logger(__name__)


def _sanitize(text: str) -> str:
    """Sanitize text for safe osascript injection.

    Escapes backslashes and double quotes to prevent AppleScript injection.

    Args:
        text: Raw text to sanitize.

    Returns:
        Sanitized text safe for embedding in osascript strings.
    """
    return text.replace("\\", "\\\\").replace('"', '\\"')


async def send_notification(
    title: str,
    message: str,
    sound: bool = True,
) -> bool:
    """Send a macOS native notification via osascript.

    Args:
        title: Notification title.
        message: Notification body text.
        sound: Whether to play the default notification sound.

    Returns:
        True if the notification was sent successfully, False otherwise.
    """
    cfg = VerdisConfig()
    if not cfg.notifications.enabled:
        logger.debug("notification_disabled", title=title)
        return False

    safe_title = _sanitize(title)
    safe_message = _sanitize(message)

    script = f'display notification "{safe_message}" with title "{safe_title}"'
    if sound:
        script += ' sound name "default"'

    try:
        result = subprocess.run(
            ["osascript", "-e", script],  # noqa: S607
            capture_output=True,
            timeout=5,
            check=False,
        )
        if result.returncode == 0:
            logger.info("notification_sent", title=title)
            return True

        logger.warning(
            "notification_failed",
            title=title,
            returncode=result.returncode,
            stderr=result.stderr.decode()[:200],
        )
        return False
    except FileNotFoundError:
        logger.warning("osascript_not_found")
        return False
    except subprocess.TimeoutExpired:
        logger.warning("notification_timeout", title=title)
        return False
