"""Health check implementations for `verdis doctor`.

9 checks in 3 categories:
  - Runtime: Ollama, Models, Memory, Apple Silicon
  - Storage: Disk Space, SQLite Integrity, Index Freshness
  - Configuration: Config Valid, Python Env
"""

from __future__ import annotations

import asyncio
import os
import platform
import shutil
import sqlite3
import sys
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import psutil
import structlog

if TYPE_CHECKING:
    from verdis.llm.ollama_client import OllamaClient

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

_DEFAULT_DB_PATH = Path.home() / ".verdis" / "verdis.db"
_DEFAULT_DISK_THRESHOLD = 5 * 1024**3  # 5 GB
_DEFAULT_MEM_THRESHOLD = 8 * 1024**3  # 8 GB


class CheckStatus(StrEnum):
    PASS = "pass"  # noqa: S105
    WARN = "warn"
    FAIL = "fail"


@dataclass
class CheckResult:
    """Result of a single health check."""

    name: str
    status: CheckStatus
    message: str
    category: str
    fix: str | None = None
    details: dict[str, Any] | None = None

    @property
    def is_ok(self) -> bool:
        """True if the check passed or warned (not a hard failure)."""
        return self.status in (CheckStatus.PASS, CheckStatus.WARN)


class HealthCheck(Protocol):
    """Protocol for all health checks."""

    name: str
    category: str

    async def run(self) -> CheckResult: ...


# ---------------------------------------------------------------------------
# Runtime checks
# ---------------------------------------------------------------------------


@dataclass
class OllamaRunningCheck:
    """Check that Ollama is running and reachable."""

    name: str = field(default="Ollama running", init=False)
    category: str = field(default="Runtime", init=False)

    client: Any = field(default=None)

    async def run(self) -> CheckResult:
        try:
            if self.client is None:
                from verdis.llm.ollama_client import OllamaClient

                client: OllamaClient = OllamaClient()
            else:
                client = self.client

            healthy = await client.health_check()

            if healthy:
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.PASS,
                    message="Ollama is running and reachable.",
                    category=self.category,
                )
            return CheckResult(
                name=self.name,
                status=CheckStatus.FAIL,
                message="Ollama is not reachable.",
                category=self.category,
                fix="Start Ollama with: ollama serve",
            )
        except Exception as exc:
            logger.warning("ollama_running_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.FAIL,
                message=f"Error checking Ollama: {exc}",
                category=self.category,
                fix="Start Ollama with: ollama serve",
            )


@dataclass
class ModelsAvailableCheck:
    """Check that required models are available in Ollama."""

    name: str = field(default="Models available", init=False)
    category: str = field(default="Runtime", init=False)

    client: Any = field(default=None)
    required_models: list[str] = field(default_factory=lambda: [])

    def __post_init__(self) -> None:
        if not self.required_models:
            try:
                from verdis.config import get_config

                cfg = get_config()
                self.required_models = [cfg.models.default_model, cfg.models.fallback_model]
            except Exception:
                from verdis.config.settings import ModelsConfig

                defaults = ModelsConfig()
                self.required_models = [defaults.default_model, defaults.fallback_model]

    async def run(self) -> CheckResult:
        try:
            if self.client is None:
                from verdis.llm.ollama_client import OllamaClient

                client: OllamaClient = OllamaClient()
            else:
                client = self.client

            models = await client.list_models()
            available_names = {m.name for m in models}

            missing = [m for m in self.required_models if m not in available_names]

            if not missing:
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.PASS,
                    message=f"All {len(self.required_models)} required model(s) available.",
                    category=self.category,
                )
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Missing model(s): {', '.join(missing)}",
                category=self.category,
                fix="Pull missing models with: " + " && ".join(f"ollama pull {m}" for m in missing),
            )
        except Exception as exc:
            logger.warning("models_available_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Could not list models: {exc}",
                category=self.category,
                fix="Ensure Ollama is running: ollama serve",
            )


@dataclass
class MemoryAvailableCheck:
    """Check that enough free RAM is available."""

    name: str = field(default="Memory available", init=False)
    category: str = field(default="Runtime", init=False)

    threshold_bytes: int = _DEFAULT_MEM_THRESHOLD

    async def run(self) -> CheckResult:
        try:
            mem = psutil.virtual_memory()
            available_gb = mem.available / 1024**3
            threshold_gb = self.threshold_bytes / 1024**3

            if mem.available >= self.threshold_bytes:
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.PASS,
                    message=(
                        f"Available RAM: {available_gb:.1f} GB (threshold: {threshold_gb:.0f} GB)."
                    ),
                    category=self.category,
                )
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=(
                    f"Low RAM: {available_gb:.1f} GB available "
                    f"(threshold: {threshold_gb:.0f} GB). Large models may be slow."
                ),
                category=self.category,
                fix="Close other applications to free memory before running analysis.",
            )
        except Exception as exc:
            logger.warning("memory_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Could not read memory info: {exc}",
                category=self.category,
            )


@dataclass
class AppleSiliconCheck:
    """Check that Apple Silicon with Metal GPU is available."""

    name: str = field(default="Apple Silicon", init=False)
    category: str = field(default="Runtime", init=False)

    async def run(self) -> CheckResult:
        try:
            machine = platform.machine()
            if machine != "arm64":
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.WARN,
                    message=(
                        f"Not running on Apple Silicon (machine={machine!r}). "
                        "GPU acceleration unavailable."
                    ),
                    category=self.category,
                )

            # Verify Metal support via system_profiler
            try:
                args = ["system_profiler", "SPDisplaysDataType", "-json"]
                proc = await asyncio.create_subprocess_exec(
                    args[0],
                    *args[1:],
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
                output = stdout.decode(errors="replace")
                metal_found = "Metal" in output or "metal" in output.lower()

                if metal_found:
                    return CheckResult(
                        name=self.name,
                        status=CheckStatus.PASS,
                        message="Apple Silicon with Metal GPU detected.",
                        category=self.category,
                    )
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.WARN,
                    message="Apple Silicon detected but Metal not confirmed in display info.",
                    category=self.category,
                )
            except (TimeoutError, FileNotFoundError):
                # system_profiler not available (e.g., in CI)
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.PASS,
                    message="Apple Silicon (arm64) detected. Metal assumed available.",
                    category=self.category,
                )
        except Exception as exc:
            logger.warning("apple_silicon_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Could not determine hardware: {exc}",
                category=self.category,
            )


# ---------------------------------------------------------------------------
# Storage checks
# ---------------------------------------------------------------------------


@dataclass
class DiskSpaceCheck:
    """Check that enough free disk space is available."""

    name: str = field(default="Disk space", init=False)
    category: str = field(default="Storage", init=False)

    path: Path = field(default_factory=Path.home)
    threshold_bytes: int = _DEFAULT_DISK_THRESHOLD

    async def run(self) -> CheckResult:
        try:
            usage = shutil.disk_usage(self.path)
            free_gb = usage.free / 1024**3
            threshold_gb = self.threshold_bytes / 1024**3

            if usage.free >= self.threshold_bytes:
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.PASS,
                    message=(
                        f"Free disk space: {free_gb:.1f} GB (threshold: {threshold_gb:.0f} GB)."
                    ),
                    category=self.category,
                )
            return CheckResult(
                name=self.name,
                status=CheckStatus.FAIL,
                message=(
                    f"Low disk space: {free_gb:.1f} GB free "
                    f"(threshold: {threshold_gb:.0f} GB). Models and DBs may fail."
                ),
                category=self.category,
                fix="Free up disk space — models and embeddings require several GB.",
            )
        except Exception as exc:
            logger.warning("disk_space_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Could not check disk space: {exc}",
                category=self.category,
            )


@dataclass
class SqliteIntegrityCheck:
    """Check SQLite database integrity."""

    name: str = field(default="SQLite integrity", init=False)
    category: str = field(default="Storage", init=False)

    db_path: Path = field(default_factory=lambda: _DEFAULT_DB_PATH)
    thorough: bool = False

    async def run(self) -> CheckResult:
        if not self.db_path.exists():
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Database not found at {self.db_path}. Run `verdis config init` first.",
                category=self.category,
                fix="verdis config init",
            )

        try:
            return await asyncio.to_thread(self._check_sync)
        except sqlite3.DatabaseError as exc:
            logger.warning("sqlite_integrity_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.FAIL,
                message=f"Database error: {exc}",
                category=self.category,
                fix="Restore from backup or re-run `verdis init`.",
            )
        except Exception as exc:
            logger.warning("sqlite_integrity_check_unexpected", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Could not check database: {exc}",
                category=self.category,
            )

    def _check_sync(self) -> CheckResult:
        """Run SQLite checks synchronously (called via asyncio.to_thread)."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            pragma = "integrity_check" if self.thorough else "quick_check"
            rows = conn.execute(f"PRAGMA {pragma}").fetchall()
            result_text = rows[0][0] if rows else "unknown"

            wal_rows = conn.execute("PRAGMA journal_mode").fetchall()
            wal_mode = wal_rows[0][0] if wal_rows else "unknown"

            freelist_rows = conn.execute("PRAGMA freelist_count").fetchall()
            freelist = int(freelist_rows[0][0]) if freelist_rows else 0

            details: dict[str, Any] = {
                "integrity": result_text,
                "journal_mode": wal_mode,
                "freelist_pages": freelist,
            }

            if result_text.lower() != "ok":
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.FAIL,
                    message=f"Database integrity check failed: {result_text}",
                    category=self.category,
                    fix="Restore from backup: cp ~/.verdis/verdis.db ~/.verdis/verdis.db.bak",
                    details=details,
                )

            # Only warn on high freelist fragmentation — WAL mode is informational only
            if freelist > 1000:
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.WARN,
                    message=f"High freelist fragmentation ({freelist} pages); consider VACUUM.",
                    category=self.category,
                    fix="Run `PRAGMA wal_checkpoint(TRUNCATE)` or `VACUUM` to defragment.",
                    details=details,
                )

            return CheckResult(
                name=self.name,
                status=CheckStatus.PASS,
                message=f"Database integrity OK (journal_mode={wal_mode}).",
                category=self.category,
                details=details,
            )
        finally:
            conn.close()


@dataclass
class IndexFreshCheck:
    """Check that the code index (embeddings) has been populated."""

    name: str = field(default="Index freshness", init=False)
    category: str = field(default="Storage", init=False)

    db_path: Path = field(default_factory=lambda: _DEFAULT_DB_PATH)

    async def run(self) -> CheckResult:
        if not self.db_path.exists():
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Database not found at {self.db_path}. Run `verdis config init` first.",
                category=self.category,
                fix="verdis config init",
            )

        try:
            return await asyncio.to_thread(self._check_sync)
        except Exception as exc:
            logger.warning("index_fresh_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Could not check index: {exc}",
                category=self.category,
            )

    def _check_sync(self) -> CheckResult:
        """Run index check synchronously (called via asyncio.to_thread)."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "embeddings" not in tables:
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.WARN,
                    message=(
                        "Embeddings table not found. Run `verdis review <path>` to build the index."
                    ),
                    category=self.category,
                    fix="verdis review <project-path> (builds index automatically)",
                )

            count_rows = conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()
            count = int(count_rows[0]) if count_rows else 0

            if count == 0:
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.WARN,
                    message=(
                        "Embeddings table is empty. "
                        "Run `verdis review <path>` to index your project."
                    ),
                    category=self.category,
                    fix="verdis review <project-path> (builds index automatically)",
                    details={"embedding_count": 0},
                )

            return CheckResult(
                name=self.name,
                status=CheckStatus.PASS,
                message=f"Index is populated ({count:,} embedding(s)).",
                category=self.category,
                details={"embedding_count": count},
            )
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Configuration checks
# ---------------------------------------------------------------------------


@dataclass
class ConfigValidCheck:
    """Check that the Verdis configuration is valid."""

    name: str = field(default="Config valid", init=False)
    category: str = field(default="Configuration", init=False)

    async def run(self) -> CheckResult:
        try:
            from verdis.config.settings import VerdisConfig

            _ = VerdisConfig()
            return CheckResult(
                name=self.name,
                status=CheckStatus.PASS,
                message="Configuration is valid.",
                category=self.category,
            )
        except Exception as exc:
            logger.warning("config_valid_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.FAIL,
                message=f"Configuration error: {exc}",
                category=self.category,
                fix="Check .verdis.toml for invalid values. Run `verdis config validate`.",
            )


@dataclass
class PythonEnvCheck:
    """Check Python version and critical package imports."""

    name: str = field(default="Python env", init=False)
    category: str = field(default="Configuration", init=False)

    _MIN_PYTHON: tuple[int, int] = field(default=(3, 12), init=False, repr=False)
    _MIN_SQLITE: str = field(default="3.46", init=False, repr=False)

    async def run(self) -> CheckResult:
        issues: list[str] = []

        # Python version
        py_ver = sys.version_info
        if (py_ver.major, py_ver.minor) < self._MIN_PYTHON:
            issues.append(
                f"Python {py_ver.major}.{py_ver.minor} < "
                f"required {self._MIN_PYTHON[0]}.{self._MIN_PYTHON[1]}"
            )

        # SQLite version
        sqlite_ver = sqlite3.sqlite_version

        def _ver_tuple(v: str) -> tuple[int, ...]:
            return tuple(int(x) for x in v.split("."))

        if _ver_tuple(sqlite_ver) < _ver_tuple(self._MIN_SQLITE):
            issues.append(f"SQLite {sqlite_ver} < required {self._MIN_SQLITE}")

        # Critical imports
        critical_packages = [
            ("structlog", "structlog"),
            ("pydantic", "pydantic"),
            ("sqlalchemy", "sqlalchemy"),
            ("httpx", "httpx"),
            ("psutil", "psutil"),
        ]
        for pkg_name, import_name in critical_packages:
            try:
                __import__(import_name)
            except ImportError:
                issues.append(f"Missing package: {pkg_name}")

        py_ver_str = f"{py_ver.major}.{py_ver.minor}.{py_ver.micro}"
        details: dict[str, Any] = {
            "python_version": py_ver_str,
            "sqlite_version": sqlite_ver,
        }

        if not issues:
            return CheckResult(
                name=self.name,
                status=CheckStatus.PASS,
                message=(
                    f"Python {py_ver_str}, SQLite {sqlite_ver} — all critical packages present."
                ),
                category=self.category,
                details=details,
            )

        if any("Python" in i or "SQLite" in i for i in issues):
            status = CheckStatus.FAIL
        else:
            status = CheckStatus.WARN

        return CheckResult(
            name=self.name,
            status=status,
            message="Environment issues: " + "; ".join(issues),
            category=self.category,
            fix="Run `uv sync` to install missing packages or upgrade Python.",
            details=details,
        )


# ---------------------------------------------------------------------------
# Daemon / macOS checks
# ---------------------------------------------------------------------------


def has_full_disk_access() -> bool:
    """Return True if the process has Full Disk Access on macOS.

    Attempts to list a TCC-protected directory.  A ``PermissionError``
    indicates Full Disk Access has not been granted.
    """
    try:
        os.listdir("/Library/Application Support/com.apple.TCC")
        return True
    except PermissionError:
        return False
    except FileNotFoundError:
        # Directory doesn't exist — not macOS or not applicable
        return True


@dataclass
class FullDiskAccessCheck:
    """Check that the process has macOS Full Disk Access."""

    name: str = field(default="Full Disk Access", init=False)
    category: str = field(default="Runtime", init=False)

    async def run(self) -> CheckResult:
        if sys.platform != "darwin":
            return CheckResult(
                name=self.name,
                status=CheckStatus.PASS,
                message="Not macOS — Full Disk Access check not applicable.",
                category=self.category,
            )

        try:
            has_access = await asyncio.to_thread(has_full_disk_access)
        except Exception as exc:
            logger.warning("full_disk_access_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Could not check Full Disk Access: {exc}",
                category=self.category,
            )

        if has_access:
            return CheckResult(
                name=self.name,
                status=CheckStatus.PASS,
                message="Full Disk Access is available.",
                category=self.category,
            )
        return CheckResult(
            name=self.name,
            status=CheckStatus.WARN,
            message=("Full Disk Access not granted. " "Daemon may not access all project files."),
            category=self.category,
            fix=(
                "Grant Full Disk Access in System Settings > "
                "Privacy & Security > Full Disk Access."
            ),
        )


@dataclass
class DaemonStatusCheck:
    """Check whether the Verdis launchd daemon is installed and running."""

    name: str = field(default="Daemon status", init=False)
    category: str = field(default="Runtime", init=False)

    async def run(self) -> CheckResult:
        if sys.platform != "darwin":
            return CheckResult(
                name=self.name,
                status=CheckStatus.PASS,
                message="Not macOS — daemon check not applicable.",
                category=self.category,
            )

        from verdis.cli.daemon import LABEL, PLIST_PATH

        if not PLIST_PATH.exists():
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message="Daemon plist not installed.",
                category=self.category,
                fix="Run `verdis daemon install` to set up the background daemon.",
            )

        uid = os.getuid()
        try:
            proc = await asyncio.create_subprocess_exec(
                "launchctl",
                "print",
                f"gui/{uid}/{LABEL}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout_bytes, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
            stdout = stdout_bytes.decode(errors="replace") if stdout_bytes else ""
        except (TimeoutError, FileNotFoundError) as exc:
            logger.warning("daemon_status_check_error", exc=str(exc))
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Could not query launchctl: {exc}",
                category=self.category,
            )

        if proc.returncode == 0:
            if "pid = " in stdout.lower() or "state = running" in stdout.lower():
                return CheckResult(
                    name=self.name,
                    status=CheckStatus.PASS,
                    message="Daemon is loaded and running.",
                    category=self.category,
                )
            return CheckResult(
                name=self.name,
                status=CheckStatus.WARN,
                message="Daemon is loaded but not currently running.",
                category=self.category,
                fix="Check logs in ~/Library/Logs/Verdis/ for errors.",
            )

        return CheckResult(
            name=self.name,
            status=CheckStatus.WARN,
            message="Daemon plist exists but service is not loaded.",
            category=self.category,
            fix="Run `verdis daemon install` to reload the daemon.",
        )


# ---------------------------------------------------------------------------
# Factory function
# ---------------------------------------------------------------------------


def get_all_checks(thorough: bool = False) -> list[Any]:
    """Return all health checks in display order.

    Args:
        thorough: If True, enable thorough SQLite integrity check.

    Returns:
        List of HealthCheck instances.
    """
    return [
        # Runtime
        OllamaRunningCheck(),
        ModelsAvailableCheck(),
        MemoryAvailableCheck(),
        AppleSiliconCheck(),
        FullDiskAccessCheck(),
        DaemonStatusCheck(),
        # Storage
        DiskSpaceCheck(),
        SqliteIntegrityCheck(thorough=thorough),
        IndexFreshCheck(),
        # Configuration
        ConfigValidCheck(),
        PythonEnvCheck(),
    ]
