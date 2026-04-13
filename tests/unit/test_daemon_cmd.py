# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false, reportAttributeAccessIssue=false
"""Unit tests for verdis daemon CLI commands and related doctor checks."""

from __future__ import annotations

import plistlib
import subprocess
from unittest.mock import MagicMock, patch

import pytest
from verdis.cli.daemon import (
    LABEL,
    _bootout_gracefully,
    generate_plist,
    validate_plist_string,
)
from verdis.cli.doctor_checks import (
    CheckStatus,
    DaemonStatusCheck,
    FullDiskAccessCheck,
    has_full_disk_access,
)

# ---------------------------------------------------------------------------
# Plist generation
# ---------------------------------------------------------------------------


class TestGeneratePlist:
    """Tests for plist generation and XML structure."""

    def test_generates_valid_plist_xml(self) -> None:
        """Plist bytes should be parseable by plistlib."""
        data = generate_plist("/usr/local/bin/uv", "/Users/test/project")
        parsed = plistlib.loads(data)
        assert isinstance(parsed, dict)

    def test_plist_contains_required_keys(self) -> None:
        """Plist must contain Label, ProgramArguments, and ProcessType."""
        data = generate_plist("/usr/local/bin/uv", "/Users/test/project")
        parsed = plistlib.loads(data)

        assert parsed["Label"] == LABEL
        assert "ProgramArguments" in parsed
        assert parsed["ProcessType"] == "Background"

    def test_program_arguments_structure(self) -> None:
        """ProgramArguments should start with uv path and include daemon run."""
        uv = "/usr/local/bin/uv"
        proj = "/Users/test/project"
        data = generate_plist(uv, proj)
        parsed = plistlib.loads(data)

        args = parsed["ProgramArguments"]
        assert args[0] == uv
        assert "run" in args
        assert "--project" in args
        assert proj in args
        assert "daemon" in args

    def test_program_arguments_first_element_is_provided_path(self) -> None:
        """ProgramArguments[0] should be the exact uv path provided."""
        uv = "/opt/homebrew/bin/uv"
        data = generate_plist(uv, "/Users/test/project")
        parsed = plistlib.loads(data)
        assert parsed["ProgramArguments"][0] == uv

    def test_keep_alive_successful_exit_false(self) -> None:
        """KeepAlive.SuccessfulExit should be false (restart on crash only)."""
        data = generate_plist("/usr/local/bin/uv", "/Users/test/project")
        parsed = plistlib.loads(data)
        assert parsed["KeepAlive"] == {"SuccessfulExit": False}

    def test_low_priority_io(self) -> None:
        """LowPriorityIO should be true."""
        data = generate_plist("/usr/local/bin/uv", "/Users/test/project")
        parsed = plistlib.loads(data)
        assert parsed["LowPriorityIO"] is True

    def test_throttle_interval(self) -> None:
        """ThrottleInterval should be 60."""
        data = generate_plist("/usr/local/bin/uv", "/Users/test/project")
        parsed = plistlib.loads(data)
        assert parsed["ThrottleInterval"] == 60

    def test_log_paths(self) -> None:
        """StandardOutPath and StandardErrorPath should point to log dir."""
        data = generate_plist("/usr/local/bin/uv", "/Users/test/project")
        parsed = plistlib.loads(data)

        assert "StandardOutPath" in parsed
        assert "StandardErrorPath" in parsed
        assert "daemon.out.log" in parsed["StandardOutPath"]
        assert "daemon.err.log" in parsed["StandardErrorPath"]


# ---------------------------------------------------------------------------
# Path validation
# ---------------------------------------------------------------------------


class TestValidatePlistString:
    """Tests for plist string validation (security)."""

    def test_accepts_safe_path(self) -> None:
        result = validate_plist_string("/usr/local/bin/uv", "test")
        assert result == "/usr/local/bin/uv"

    def test_accepts_path_with_spaces(self) -> None:
        result = validate_plist_string("/Users/My User/project", "test")
        assert result == "/Users/My User/project"

    def test_rejects_null_bytes(self) -> None:
        with pytest.raises(ValueError, match="null bytes"):
            validate_plist_string("/usr/bin/\x00evil", "test")

    def test_rejects_path_traversal(self) -> None:
        with pytest.raises(ValueError, match="path traversal"):
            validate_plist_string("/usr/../etc/passwd", "test")

    def test_rejects_control_characters(self) -> None:
        with pytest.raises(ValueError, match="control characters"):
            validate_plist_string("/usr/bin/\x01evil", "test")

    def test_rejects_newlines(self) -> None:
        with pytest.raises(ValueError, match="control characters"):
            validate_plist_string("/usr/bin/uv\n--malicious", "test")

    def test_rejects_shell_metacharacters(self) -> None:
        with pytest.raises(ValueError, match="disallowed characters"):
            validate_plist_string("/usr/bin/uv;rm -rf /", "test")

    def test_rejects_backticks(self) -> None:
        with pytest.raises(ValueError, match="disallowed characters"):
            validate_plist_string("`whoami`", "test")

    def test_plist_generation_rejects_bad_uv_path(self) -> None:
        with pytest.raises(ValueError, match="path traversal"):
            generate_plist("/usr/../bin/uv", "/Users/test/project")

    def test_plist_generation_rejects_bad_project_dir(self) -> None:
        with pytest.raises(ValueError, match="path traversal"):
            generate_plist("/usr/bin/uv", "/Users/test/../../../etc")


# ---------------------------------------------------------------------------
# Install command
# ---------------------------------------------------------------------------


class TestInstall:
    """Tests for the daemon install command."""

    @patch("verdis.cli.daemon.shutil.which")
    def test_install_resolves_uv_path(self, mock_which: MagicMock) -> None:
        """Install should call shutil.which('uv') to resolve the binary."""
        mock_which.return_value = None

        from typer.testing import CliRunner
        from verdis.cli.daemon import daemon_app

        runner = CliRunner()
        result = runner.invoke(daemon_app, ["install"])

        mock_which.assert_called_once_with("uv")
        assert result.exit_code != 0  # Should fail since uv not found

    @patch("verdis.cli.daemon._find_project_dir")
    @patch("verdis.cli.daemon.shutil.which")
    def test_install_fails_when_uv_not_found(
        self, mock_which: MagicMock, mock_find: MagicMock
    ) -> None:
        """Install should exit 1 when uv is not on PATH."""
        mock_which.return_value = None

        from typer.testing import CliRunner
        from verdis.cli.daemon import daemon_app

        runner = CliRunner()
        result = runner.invoke(daemon_app, ["install"])

        assert result.exit_code == 1
        assert "uv" in result.output.lower() or "uv" in (result.stdout or "").lower()


# ---------------------------------------------------------------------------
# Uninstall command
# ---------------------------------------------------------------------------


class TestUninstall:
    """Tests for the daemon uninstall command."""

    @patch("verdis.cli.daemon.PLIST_PATH")
    @patch("verdis.cli.daemon.subprocess.run")
    @patch("verdis.cli.daemon._get_uid", return_value=501)
    def test_uninstall_handles_not_loaded(
        self,
        mock_uid: MagicMock,
        mock_run: MagicMock,
        mock_plist_path: MagicMock,
    ) -> None:
        """Uninstall should handle 'not loaded' gracefully."""
        mock_run.side_effect = subprocess.CalledProcessError(
            3, "launchctl", stderr="Could not find service"
        )
        mock_plist_path.exists.return_value = False

        from typer.testing import CliRunner
        from verdis.cli.daemon import daemon_app

        runner = CliRunner()
        result = runner.invoke(daemon_app, ["uninstall"])

        # Should not crash; exit code 0
        assert result.exit_code == 0

    @patch("verdis.cli.daemon.PLIST_PATH")
    @patch("verdis.cli.daemon.subprocess.run")
    @patch("verdis.cli.daemon._get_uid", return_value=501)
    def test_uninstall_removes_plist(
        self,
        mock_uid: MagicMock,
        mock_run: MagicMock,
        mock_plist_path: MagicMock,
    ) -> None:
        """Uninstall should delete plist file when it exists."""
        mock_run.return_value = MagicMock(returncode=0)
        mock_plist_path.exists.return_value = True

        from typer.testing import CliRunner
        from verdis.cli.daemon import daemon_app

        runner = CliRunner()
        result = runner.invoke(daemon_app, ["uninstall"])

        mock_plist_path.unlink.assert_called_once()
        assert result.exit_code == 0


# ---------------------------------------------------------------------------
# Status command
# ---------------------------------------------------------------------------


class TestStatus:
    """Tests for the daemon status command."""

    @patch("verdis.cli.daemon.PLIST_PATH")
    def test_status_not_installed(self, mock_plist_path: MagicMock) -> None:
        """Status should report not-installed when plist doesn't exist."""
        mock_plist_path.exists.return_value = False

        from typer.testing import CliRunner
        from verdis.cli.daemon import daemon_app

        runner = CliRunner()
        result = runner.invoke(daemon_app, ["status"])

        assert "not-installed" in result.output

    @patch("verdis.cli.daemon.subprocess.run")
    @patch("verdis.cli.daemon._get_uid", return_value=501)
    @patch("verdis.cli.daemon.PLIST_PATH")
    def test_status_running(
        self,
        mock_plist_path: MagicMock,
        mock_uid: MagicMock,
        mock_run: MagicMock,
    ) -> None:
        """Status should report running when launchctl shows pid."""
        mock_plist_path.exists.return_value = True
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="pid = 12345\nstate = running\n",
        )

        from typer.testing import CliRunner
        from verdis.cli.daemon import daemon_app

        runner = CliRunner()
        result = runner.invoke(daemon_app, ["status"])

        assert "running" in result.output

    @patch("verdis.cli.daemon.subprocess.run")
    @patch("verdis.cli.daemon._get_uid", return_value=501)
    @patch("verdis.cli.daemon.PLIST_PATH")
    def test_status_stopped(
        self,
        mock_plist_path: MagicMock,
        mock_uid: MagicMock,
        mock_run: MagicMock,
    ) -> None:
        """Status should report stopped when loaded but no pid."""
        mock_plist_path.exists.return_value = True
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="state = waiting\n",
        )

        from typer.testing import CliRunner
        from verdis.cli.daemon import daemon_app

        runner = CliRunner()
        result = runner.invoke(daemon_app, ["status"])

        assert "stopped" in result.output

    @patch("verdis.cli.daemon.subprocess.run")
    @patch("verdis.cli.daemon._get_uid", return_value=501)
    @patch("verdis.cli.daemon.PLIST_PATH")
    def test_status_not_loaded(
        self,
        mock_plist_path: MagicMock,
        mock_uid: MagicMock,
        mock_run: MagicMock,
    ) -> None:
        """Status should report not-installed when launchctl fails."""
        mock_plist_path.exists.return_value = True
        mock_run.return_value = MagicMock(
            returncode=113,
            stdout="",
        )

        from typer.testing import CliRunner
        from verdis.cli.daemon import daemon_app

        runner = CliRunner()
        result = runner.invoke(daemon_app, ["status"])

        assert "not-installed" in result.output


# ---------------------------------------------------------------------------
# Bootout helper
# ---------------------------------------------------------------------------


class TestBootoutGracefully:
    """Tests for the _bootout_gracefully helper."""

    @patch("verdis.cli.daemon.subprocess.run")
    def test_handles_not_loaded_error(self, mock_run: MagicMock) -> None:
        """Should not raise when launchctl says 'not loaded'."""
        mock_run.side_effect = subprocess.CalledProcessError(3, "launchctl", stderr="not loaded")
        # Should not raise
        _bootout_gracefully(501)

    @patch("verdis.cli.daemon.subprocess.run")
    def test_handles_could_not_find_error(self, mock_run: MagicMock) -> None:
        """Should not raise when launchctl says 'could not find'."""
        mock_run.side_effect = subprocess.CalledProcessError(
            3, "launchctl", stderr="Could not find service"
        )
        # Should not raise
        _bootout_gracefully(501)

    @patch("verdis.cli.daemon.subprocess.run")
    def test_handles_success(self, mock_run: MagicMock) -> None:
        """Should succeed when bootout works."""
        mock_run.return_value = MagicMock(returncode=0)
        # Should not raise
        _bootout_gracefully(501)


# ---------------------------------------------------------------------------
# FullDiskAccessCheck
# ---------------------------------------------------------------------------


class TestFullDiskAccessCheck:
    """Tests for the FullDiskAccessCheck doctor check."""

    def test_has_full_disk_access_returns_true(self) -> None:
        """has_full_disk_access returns True when os.listdir succeeds."""
        with patch("verdis.cli.doctor_checks.os.listdir", return_value=[]):
            assert has_full_disk_access() is True

    def test_has_full_disk_access_returns_false_on_permission_error(self) -> None:
        """has_full_disk_access returns False on PermissionError."""
        with patch(
            "verdis.cli.doctor_checks.os.listdir",
            side_effect=PermissionError("denied"),
        ):
            assert has_full_disk_access() is False

    def test_has_full_disk_access_returns_true_on_not_found(self) -> None:
        """has_full_disk_access returns True when directory doesn't exist."""
        with patch(
            "verdis.cli.doctor_checks.os.listdir",
            side_effect=FileNotFoundError("not found"),
        ):
            assert has_full_disk_access() is True

    @pytest.mark.asyncio()
    async def test_check_pass_when_has_access(self) -> None:
        """FullDiskAccessCheck should pass when access is available."""
        check = FullDiskAccessCheck()
        with patch("verdis.cli.doctor_checks.has_full_disk_access", return_value=True):
            result = await check.run()
            assert result.status == CheckStatus.PASS

    @pytest.mark.asyncio()
    async def test_check_warn_when_no_access(self) -> None:
        """FullDiskAccessCheck should warn when access is denied."""
        check = FullDiskAccessCheck()
        with patch("verdis.cli.doctor_checks.has_full_disk_access", return_value=False):
            result = await check.run()
            assert result.status == CheckStatus.WARN
            assert result.fix is not None

    @pytest.mark.asyncio()
    async def test_check_pass_on_non_darwin(self) -> None:
        """FullDiskAccessCheck should pass on non-macOS platforms."""
        check = FullDiskAccessCheck()
        with patch("verdis.cli.doctor_checks.sys") as mock_sys:
            mock_sys.platform = "linux"
            result = await check.run()
            assert result.status == CheckStatus.PASS
            assert "not applicable" in result.message.lower() or "Not macOS" in result.message


# ---------------------------------------------------------------------------
# DaemonStatusCheck
# ---------------------------------------------------------------------------


class TestDaemonStatusCheck:
    """Tests for the DaemonStatusCheck doctor check."""

    @pytest.mark.asyncio()
    async def test_check_warn_when_plist_missing(self) -> None:
        """DaemonStatusCheck should warn when plist is not installed."""
        check = DaemonStatusCheck()
        with patch("verdis.cli.daemon.PLIST_PATH") as mock_path:
            mock_path.exists.return_value = False
            result = await check.run()
            assert result.status == CheckStatus.WARN
            assert "not installed" in result.message.lower()

    @pytest.mark.asyncio()
    async def test_check_pass_when_running(self) -> None:
        """DaemonStatusCheck should pass when daemon is running."""
        check = DaemonStatusCheck()

        async def fake_communicate() -> tuple[bytes, bytes]:
            return (b"pid = 12345\nstate = running\n", b"")

        mock_proc = MagicMock()
        mock_proc.returncode = 0
        mock_proc.communicate = fake_communicate

        with (
            patch("verdis.cli.daemon.PLIST_PATH") as mock_path,
            patch("verdis.cli.doctor_checks.os.getuid", return_value=501),
            patch(
                "verdis.cli.doctor_checks.asyncio.create_subprocess_exec",
                return_value=mock_proc,
            ),
        ):
            mock_path.exists.return_value = True
            result = await check.run()
            assert result.status == CheckStatus.PASS

    @pytest.mark.asyncio()
    async def test_check_pass_on_non_darwin(self) -> None:
        """DaemonStatusCheck should pass on non-macOS platforms."""
        check = DaemonStatusCheck()
        with patch("verdis.cli.doctor_checks.sys") as mock_sys:
            mock_sys.platform = "linux"
            result = await check.run()
            assert result.status == CheckStatus.PASS


# ---------------------------------------------------------------------------
# get_all_checks includes new checks
# ---------------------------------------------------------------------------


class TestGetAllChecks:
    """Verify get_all_checks includes the new daemon/FDA checks."""

    def test_includes_full_disk_access_check(self) -> None:
        from verdis.cli.doctor_checks import get_all_checks

        checks = get_all_checks()
        names = [c.name for c in checks]
        assert "Full Disk Access" in names

    def test_includes_daemon_status_check(self) -> None:
        from verdis.cli.doctor_checks import get_all_checks

        checks = get_all_checks()
        names = [c.name for c in checks]
        assert "Daemon status" in names
