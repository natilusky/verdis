"""Tests for macOS native notification delivery."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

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


def _mock_process(returncode: int = 0, stderr: bytes = b"") -> AsyncMock:
    """Create a mock async process with communicate()."""
    proc = AsyncMock()
    proc.returncode = returncode
    proc.communicate = AsyncMock(return_value=(b"", stderr))
    return proc


class TestSendNotification:
    @pytest.mark.asyncio()
    async def test_sends_osascript_command(self) -> None:
        mock_proc = _mock_process(returncode=0)
        with (
            patch(
                "verdis.notifications.notify.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
                return_value=mock_proc,
            ) as mock_exec,
            patch("verdis.notifications.notify.get_config") as mock_get_cfg,
        ):
            mock_get_cfg.return_value.notifications.enabled = True
            result = await send_notification("Test Title", "Test Message")

        assert result is True
        mock_exec.assert_called_once()
        args = mock_exec.call_args[0]
        assert args[0] == "osascript"
        assert args[1] == "-e"
        assert "Test Title" in args[2]
        assert "Test Message" in args[2]
        assert 'sound name "default"' in args[2]

    @pytest.mark.asyncio()
    async def test_no_sound(self) -> None:
        mock_proc = _mock_process(returncode=0)
        with (
            patch(
                "verdis.notifications.notify.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
                return_value=mock_proc,
            ) as mock_exec,
            patch("verdis.notifications.notify.get_config") as mock_get_cfg,
        ):
            mock_get_cfg.return_value.notifications.enabled = True
            await send_notification("Title", "Msg", sound=False)

        script = mock_exec.call_args[0][2]
        assert "sound name" not in script

    @pytest.mark.asyncio()
    async def test_respects_disabled(self) -> None:
        with (
            patch(
                "verdis.notifications.notify.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
            ) as mock_exec,
            patch("verdis.notifications.notify.get_config") as mock_get_cfg,
        ):
            mock_get_cfg.return_value.notifications.enabled = False
            result = await send_notification("Title", "Message")

        assert result is False
        mock_exec.assert_not_called()

    @pytest.mark.asyncio()
    async def test_sanitizes_quotes_in_message(self) -> None:
        mock_proc = _mock_process(returncode=0)
        with (
            patch(
                "verdis.notifications.notify.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
                return_value=mock_proc,
            ) as mock_exec,
            patch("verdis.notifications.notify.get_config") as mock_get_cfg,
        ):
            mock_get_cfg.return_value.notifications.enabled = True
            await send_notification('He said "hello"', 'Path is "C:\\test"')

        script = mock_exec.call_args[0][2]
        # Quotes should be escaped, not raw
        assert '"hello"' not in script.replace('\\"', "")
        assert '\\"hello\\"' in script

    @pytest.mark.asyncio()
    async def test_handles_osascript_not_found(self) -> None:
        with (
            patch(
                "verdis.notifications.notify.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
                side_effect=FileNotFoundError,
            ),
            patch("verdis.notifications.notify.get_config") as mock_get_cfg,
        ):
            mock_get_cfg.return_value.notifications.enabled = True
            result = await send_notification("Title", "Message")

        assert result is False

    @pytest.mark.asyncio()
    async def test_handles_timeout(self) -> None:
        mock_proc = _mock_process()
        mock_proc.communicate = AsyncMock(side_effect=TimeoutError)
        with (
            patch(
                "verdis.notifications.notify.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
                return_value=mock_proc,
            ),
            patch("verdis.notifications.notify.get_config") as mock_get_cfg,
        ):
            mock_get_cfg.return_value.notifications.enabled = True
            result = await send_notification("Title", "Message")

        assert result is False

    @pytest.mark.asyncio()
    async def test_handles_nonzero_return(self) -> None:
        mock_proc = _mock_process(returncode=1, stderr=b"error")
        with (
            patch(
                "verdis.notifications.notify.asyncio.create_subprocess_exec",
                new_callable=AsyncMock,
                return_value=mock_proc,
            ),
            patch("verdis.notifications.notify.get_config") as mock_get_cfg,
        ):
            mock_get_cfg.return_value.notifications.enabled = True
            result = await send_notification("Title", "Message")

        assert result is False
