"""Tests for macOS native notification delivery."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest
from verdis.notifications.notify import _sanitize, send_notification


class TestSanitize:
    def test_escapes_double_quotes(self) -> None:
        assert _sanitize('hello "world"') == 'hello \\"world\\"'

    def test_escapes_backslashes(self) -> None:
        assert _sanitize("path\\to\\file") == "path\\\\to\\\\file"

    def test_escapes_both(self) -> None:
        result = _sanitize('say "hello\\there"')
        assert result == 'say \\"hello\\\\there\\"'

    def test_plain_text_unchanged(self) -> None:
        assert _sanitize("hello world") == "hello world"

    def test_empty_string(self) -> None:
        assert _sanitize("") == ""


class TestSendNotification:
    @pytest.mark.asyncio()
    async def test_sends_osascript_command(self) -> None:
        with (
            patch("verdis.notifications.notify.subprocess.run") as mock_run,
            patch("verdis.notifications.notify.VerdisConfig") as mock_cfg_cls,
        ):
            mock_cfg_cls.return_value.notifications.enabled = True
            mock_run.return_value.returncode = 0
            result = await send_notification("Test Title", "Test Message")

        assert result is True
        mock_run.assert_called_once()
        args = mock_run.call_args
        cmd = args[0][0]
        assert cmd[0] == "osascript"
        assert cmd[1] == "-e"
        assert "Test Title" in cmd[2]
        assert "Test Message" in cmd[2]
        assert 'sound name "default"' in cmd[2]

    @pytest.mark.asyncio()
    async def test_no_sound(self) -> None:
        with (
            patch("verdis.notifications.notify.subprocess.run") as mock_run,
            patch("verdis.notifications.notify.VerdisConfig") as mock_cfg_cls,
        ):
            mock_cfg_cls.return_value.notifications.enabled = True
            mock_run.return_value.returncode = 0
            await send_notification("Title", "Msg", sound=False)

        cmd = mock_run.call_args[0][0]
        assert "sound name" not in cmd[2]

    @pytest.mark.asyncio()
    async def test_respects_disabled(self) -> None:
        with (
            patch("verdis.notifications.notify.subprocess.run") as mock_run,
            patch("verdis.notifications.notify.VerdisConfig") as mock_cfg_cls,
        ):
            mock_cfg_cls.return_value.notifications.enabled = False
            result = await send_notification("Title", "Message")

        assert result is False
        mock_run.assert_not_called()

    @pytest.mark.asyncio()
    async def test_sanitizes_quotes_in_message(self) -> None:
        with (
            patch("verdis.notifications.notify.subprocess.run") as mock_run,
            patch("verdis.notifications.notify.VerdisConfig") as mock_cfg_cls,
        ):
            mock_cfg_cls.return_value.notifications.enabled = True
            mock_run.return_value.returncode = 0
            await send_notification('He said "hello"', 'Path is "C:\\test"')

        cmd = mock_run.call_args[0][0]
        script = cmd[2]
        # Quotes should be escaped, not raw
        assert '"hello"' not in script.replace('\\"', "")
        assert '\\"hello\\"' in script

    @pytest.mark.asyncio()
    async def test_handles_osascript_not_found(self) -> None:
        with (
            patch(
                "verdis.notifications.notify.subprocess.run",
                side_effect=FileNotFoundError,
            ),
            patch("verdis.notifications.notify.VerdisConfig") as mock_cfg_cls,
        ):
            mock_cfg_cls.return_value.notifications.enabled = True
            result = await send_notification("Title", "Message")

        assert result is False

    @pytest.mark.asyncio()
    async def test_handles_timeout(self) -> None:
        with (
            patch(
                "verdis.notifications.notify.subprocess.run",
                side_effect=subprocess.TimeoutExpired(cmd="osascript", timeout=5),
            ),
            patch("verdis.notifications.notify.VerdisConfig") as mock_cfg_cls,
        ):
            mock_cfg_cls.return_value.notifications.enabled = True
            result = await send_notification("Title", "Message")

        assert result is False

    @pytest.mark.asyncio()
    async def test_handles_nonzero_return(self) -> None:
        with (
            patch("verdis.notifications.notify.subprocess.run") as mock_run,
            patch("verdis.notifications.notify.VerdisConfig") as mock_cfg_cls,
        ):
            mock_cfg_cls.return_value.notifications.enabled = True
            mock_run.return_value.returncode = 1
            mock_run.return_value.stderr = b"error"
            result = await send_notification("Title", "Message")

        assert result is False
