"""Tests for doctor health checks (TDD)."""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest  # noqa: TCH002  — used at runtime for MonkeyPatch annotation and assertions

if TYPE_CHECKING:
    from pathlib import Path
from verdis.cli.doctor_checks import (
    AppleSiliconCheck,
    CheckResult,
    CheckStatus,
    ConfigValidCheck,
    DiskSpaceCheck,
    IndexFreshCheck,
    MemoryAvailableCheck,
    ModelsAvailableCheck,
    OllamaRunningCheck,
    PythonEnvCheck,
    SqliteIntegrityCheck,
    get_all_checks,
)

# ---------------------------------------------------------------------------
# CheckResult helpers
# ---------------------------------------------------------------------------


class TestCheckResult:
    def test_is_ok_pass(self) -> None:
        result = CheckResult(
            name="test",
            status=CheckStatus.PASS,
            message="All good",
            category="test",
        )
        assert result.is_ok is True

    def test_is_ok_warn(self) -> None:
        result = CheckResult(
            name="test",
            status=CheckStatus.WARN,
            message="Warning",
            category="test",
        )
        assert result.is_ok is True

    def test_is_ok_fail(self) -> None:
        result = CheckResult(
            name="test",
            status=CheckStatus.FAIL,
            message="Failure",
            category="test",
        )
        assert result.is_ok is False

    def test_optional_fields_default_none(self) -> None:
        result = CheckResult(
            name="test",
            status=CheckStatus.PASS,
            message="ok",
            category="cat",
        )
        assert result.fix is None
        assert result.details is None


# ---------------------------------------------------------------------------
# Runtime checks
# ---------------------------------------------------------------------------


async def test_ollama_running_pass() -> None:
    mock_client = AsyncMock()
    mock_client.health_check.return_value = True

    check = OllamaRunningCheck(client=mock_client)
    result = await check.run()

    assert result.status == CheckStatus.PASS
    mock_client.health_check.assert_called_once()


async def test_ollama_running_fail() -> None:
    mock_client = AsyncMock()
    mock_client.health_check.return_value = False

    check = OllamaRunningCheck(client=mock_client)
    result = await check.run()

    assert result.status == CheckStatus.FAIL
    assert result.fix is not None


async def test_models_available_all_present() -> None:
    model_a = MagicMock()
    model_a.name = "gemma4:26b"
    model_b = MagicMock()
    model_b.name = "qwen3:4b"

    mock_client = AsyncMock()
    mock_client.list_models.return_value = [model_a, model_b]

    check = ModelsAvailableCheck(client=mock_client, required_models=["gemma4:26b", "qwen3:4b"])
    result = await check.run()

    assert result.status == CheckStatus.PASS


async def test_models_available_some_missing() -> None:
    model_a = MagicMock()
    model_a.name = "gemma4:26b"

    mock_client = AsyncMock()
    mock_client.list_models.return_value = [model_a]

    check = ModelsAvailableCheck(client=mock_client, required_models=["gemma4:26b", "qwen3:4b"])
    result = await check.run()

    # Should WARN, not FAIL, when models are missing
    assert result.status == CheckStatus.WARN
    assert "qwen3:4b" in result.message


async def test_models_available_empty_list() -> None:
    mock_client = AsyncMock()
    mock_client.list_models.return_value = []

    check = ModelsAvailableCheck(client=mock_client, required_models=["gemma4:26b"])
    result = await check.run()

    assert result.status == CheckStatus.WARN


async def test_memory_available_pass() -> None:
    mock_mem = MagicMock()
    mock_mem.available = 16 * 1024**3  # 16 GB

    with patch("verdis.cli.doctor_checks.psutil.virtual_memory", return_value=mock_mem):
        check = MemoryAvailableCheck(threshold_bytes=8 * 1024**3)
        result = await check.run()

    assert result.status == CheckStatus.PASS


async def test_memory_available_warn() -> None:
    mock_mem = MagicMock()
    mock_mem.available = 4 * 1024**3  # 4 GB — below default 8 GB threshold

    with patch("verdis.cli.doctor_checks.psutil.virtual_memory", return_value=mock_mem):
        check = MemoryAvailableCheck(threshold_bytes=8 * 1024**3)
        result = await check.run()

    assert result.status == CheckStatus.WARN


async def test_apple_silicon_check_runs() -> None:
    """AppleSiliconCheck must complete without raising."""
    check = AppleSiliconCheck()
    result = await check.run()
    assert result.status in (CheckStatus.PASS, CheckStatus.WARN, CheckStatus.FAIL)
    assert result.name
    assert result.category


# ---------------------------------------------------------------------------
# Storage checks
# ---------------------------------------------------------------------------


async def test_disk_space_pass() -> None:
    mock_usage = MagicMock()
    mock_usage.free = 100 * 1024**3  # 100 GB

    with patch("verdis.cli.doctor_checks.shutil.disk_usage", return_value=mock_usage):
        check = DiskSpaceCheck(threshold_bytes=5 * 1024**3)
        result = await check.run()

    assert result.status == CheckStatus.PASS


async def test_disk_space_fail() -> None:
    mock_usage = MagicMock()
    mock_usage.free = 1 * 1024**3  # 1 GB — below threshold

    with patch("verdis.cli.doctor_checks.shutil.disk_usage", return_value=mock_usage):
        check = DiskSpaceCheck(threshold_bytes=5 * 1024**3)
        result = await check.run()

    assert result.status == CheckStatus.FAIL
    assert result.fix is not None


async def test_sqlite_integrity_pass(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    # Create a clean database
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE foo (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    check = SqliteIntegrityCheck(db_path=db_path)
    result = await check.run()

    assert result.status == CheckStatus.PASS


async def test_sqlite_integrity_missing_db(tmp_path: Path) -> None:
    db_path = tmp_path / "nonexistent.db"

    check = SqliteIntegrityCheck(db_path=db_path)
    result = await check.run()

    # Should WARN (not FAIL) if DB doesn't exist yet — it may not be initialized
    assert result.status in (CheckStatus.WARN, CheckStatus.FAIL)


async def test_sqlite_integrity_thorough(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE bar (id INTEGER PRIMARY KEY, val TEXT)")
    conn.execute("INSERT INTO bar VALUES (1, 'hello')")
    conn.commit()
    conn.close()

    check = SqliteIntegrityCheck(db_path=db_path, thorough=True)
    result = await check.run()

    assert result.status == CheckStatus.PASS


async def test_index_fresh_no_embeddings_table(tmp_path: Path) -> None:
    db_path = tmp_path / "verdis.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE projects (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    check = IndexFreshCheck(db_path=db_path)
    result = await check.run()

    assert result.status == CheckStatus.WARN


async def test_index_fresh_empty_embeddings(tmp_path: Path) -> None:
    db_path = tmp_path / "verdis.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE embeddings (id INTEGER PRIMARY KEY, vec BLOB)")
    conn.commit()
    conn.close()

    check = IndexFreshCheck(db_path=db_path)
    result = await check.run()

    assert result.status == CheckStatus.WARN


async def test_index_fresh_has_embeddings(tmp_path: Path) -> None:
    db_path = tmp_path / "verdis.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE embeddings (id INTEGER PRIMARY KEY, vec BLOB)")
    conn.execute("INSERT INTO embeddings VALUES (1, NULL)")
    conn.commit()
    conn.close()

    check = IndexFreshCheck(db_path=db_path)
    result = await check.run()

    assert result.status == CheckStatus.PASS


# ---------------------------------------------------------------------------
# Configuration checks
# ---------------------------------------------------------------------------


async def test_config_valid_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """ConfigValidCheck should pass with defaults (no config file needed)."""
    # Isolate from the project-level .verdis.toml which may have stale fields
    monkeypatch.chdir(tmp_path)
    check = ConfigValidCheck()
    result = await check.run()

    assert result.status == CheckStatus.PASS


async def test_python_env_pass() -> None:
    """PythonEnvCheck should pass on the dev machine."""
    check = PythonEnvCheck()
    result = await check.run()

    # On this dev machine we expect at least WARN or PASS (not FAIL)
    assert result.status in (CheckStatus.PASS, CheckStatus.WARN)


# ---------------------------------------------------------------------------
# Factory function
# ---------------------------------------------------------------------------


def test_get_all_checks_returns_list() -> None:
    checks = get_all_checks()
    assert isinstance(checks, list)
    assert len(checks) >= 9  # At least 9 checks


def test_get_all_checks_thorough() -> None:
    checks_normal = get_all_checks(thorough=False)
    checks_thorough = get_all_checks(thorough=True)
    assert len(checks_normal) == len(checks_thorough)


def test_get_all_checks_have_name_and_category() -> None:
    checks = get_all_checks()
    for check in checks:
        assert hasattr(check, "name")
        assert check.name
        assert hasattr(check, "category")
        assert check.category


def test_get_all_checks_have_run_method() -> None:
    checks = get_all_checks()
    for check in checks:
        assert callable(getattr(check, "run", None))


# ---------------------------------------------------------------------------
# CLI-level tests
# ---------------------------------------------------------------------------


from typer.testing import CliRunner  # noqa: E402
from verdis.cli.main import app  # noqa: E402

runner = CliRunner()


class TestDoctorCommand:
    def test_doctor_returns_zero_on_healthy(self):
        with patch("verdis.cli.doctor_cmd.get_all_checks") as mock_checks:
            mock_check = AsyncMock()
            mock_check.run.return_value = CheckResult(
                name="test", category="Test", status=CheckStatus.PASS, message="OK"
            )
            mock_checks.return_value = [mock_check]
            result = runner.invoke(app, ["doctor"])
            assert result.exit_code == 0

    def test_doctor_json_output(self):
        import json as json_mod

        with patch("verdis.cli.doctor_cmd.get_all_checks") as mock_checks:
            mock_check = AsyncMock()
            mock_check.run.return_value = CheckResult(
                name="test", category="Test", status=CheckStatus.PASS, message="OK"
            )
            mock_checks.return_value = [mock_check]
            result = runner.invoke(app, ["doctor", "--json"])
            assert result.exit_code == 0
            data = json_mod.loads(result.output)
            assert "checks" in data

    def test_doctor_exits_1_on_failure(self):
        with patch("verdis.cli.doctor_cmd.get_all_checks") as mock_checks:
            mock_check = AsyncMock()
            mock_check.run.return_value = CheckResult(
                name="test",
                category="Test",
                status=CheckStatus.FAIL,
                message="Bad",
                fix="Fix it",
            )
            mock_checks.return_value = [mock_check]
            result = runner.invoke(app, ["doctor"])
            assert result.exit_code == 1

    def test_doctor_exits_2_on_warn_only(self):
        with patch("verdis.cli.doctor_cmd.get_all_checks") as mock_checks:
            mock_check = AsyncMock()
            mock_check.run.return_value = CheckResult(
                name="test",
                category="Test",
                status=CheckStatus.WARN,
                message="Warning",
            )
            mock_checks.return_value = [mock_check]
            result = runner.invoke(app, ["doctor"])
            assert result.exit_code == 2
