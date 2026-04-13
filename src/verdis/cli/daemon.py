# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false
"""Verdis daemon CLI sub-commands: install, uninstall, status, run.

Manages the Verdis background daemon via macOS launchd.  The ``install``
command generates a LaunchAgent plist, ``uninstall`` removes it,
``status`` reports whether the daemon is loaded, and ``run`` is the
actual entry point that launchd invokes.
"""

from __future__ import annotations

import asyncio
import os
import plistlib
import re
import shutil
import subprocess
from pathlib import Path

import structlog
import typer
from rich.console import Console

daemon_app = typer.Typer(
    name="daemon",
    help="Manage the Verdis background daemon (macOS launchd).",
    no_args_is_help=True,
)

console = Console()
err_console = Console(stderr=True)
logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LABEL = "com.verdis.daemon"
PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
LOG_DIR = Path.home() / "Library" / "Logs" / "Verdis"
STDOUT_LOG = LOG_DIR / "daemon.out.log"
STDERR_LOG = LOG_DIR / "daemon.err.log"

_SAFE_VALUE_RE = re.compile(r"^[a-zA-Z0-9._/ -]+$")


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def validate_plist_string(value: str, field_name: str = "value") -> str:
    """Validate that a plist string value contains only safe characters.

    Args:
        value: The string value to validate.
        field_name: Human-readable field name for error messages.

    Returns:
        The validated string.

    Raises:
        ValueError: If the value contains unsafe characters.
    """
    if "\x00" in value:
        msg = f"{field_name} contains null bytes"
        raise ValueError(msg)

    if ".." in value:
        msg = f"{field_name} contains path traversal (..)"
        raise ValueError(msg)

    # Check for control characters (except space)
    if any(ord(c) < 0x20 and c != " " for c in value):
        msg = f"{field_name} contains control characters"
        raise ValueError(msg)

    if not _SAFE_VALUE_RE.match(value):
        msg = f"{field_name} contains disallowed characters: {value!r}"
        raise ValueError(msg)

    return value


def _get_uid() -> int:
    """Return the current user's UID."""
    return os.getuid()


# ---------------------------------------------------------------------------
# Plist generation
# ---------------------------------------------------------------------------


def generate_plist(uv_path: str, project_dir: str) -> bytes:
    """Generate a launchd plist XML as bytes.

    Args:
        uv_path: Absolute path to the ``uv`` binary.
        project_dir: Absolute path to the Verdis project directory.

    Returns:
        Plist XML as bytes.

    Raises:
        ValueError: If any path value fails validation.
    """
    validate_plist_string(uv_path, "uv_path")
    validate_plist_string(project_dir, "project_dir")
    validate_plist_string(str(STDOUT_LOG), "stdout_log")
    validate_plist_string(str(STDERR_LOG), "stderr_log")

    plist_dict: dict[str, object] = {
        "Label": LABEL,
        "ProgramArguments": [
            uv_path,
            "run",
            "--project",
            project_dir,
            "verdis",
            "daemon",
            "run",
        ],
        "ProcessType": "Background",
        "LowPriorityIO": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 60,
        "StandardOutPath": str(STDOUT_LOG),
        "StandardErrorPath": str(STDERR_LOG),
    }

    return plistlib.dumps(plist_dict, fmt=plistlib.FMT_XML)


# ---------------------------------------------------------------------------
# daemon install
# ---------------------------------------------------------------------------


@daemon_app.command("install")
def install() -> None:
    """Generate and load the Verdis LaunchAgent plist."""
    # Resolve uv path
    uv_path = shutil.which("uv")
    if uv_path is None:
        err_console.print(
            "[bold red]Error:[/bold red] Could not find `uv` on PATH. "
            "Install it: https://docs.astral.sh/uv/"
        )
        raise typer.Exit(code=1)

    # Resolve project directory (the directory containing pyproject.toml)
    project_dir = _find_project_dir()
    if project_dir is None:
        err_console.print(
            "[bold red]Error:[/bold red] Could not locate Verdis project directory "
            "(no pyproject.toml found)."
        )
        raise typer.Exit(code=1)

    try:
        plist_bytes = generate_plist(uv_path, str(project_dir))
    except ValueError as exc:
        err_console.print(f"[bold red]Error:[/bold red] Invalid path: {exc}")
        raise typer.Exit(code=1) from None

    # Ensure log directory exists
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # Ensure LaunchAgents directory exists
    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Write plist
    PLIST_PATH.write_bytes(plist_bytes)
    logger.info("plist_written", path=str(PLIST_PATH))

    # Load via launchctl
    uid = _get_uid()
    try:
        subprocess.run(  # noqa: S603
            ["launchctl", "bootstrap", f"gui/{uid}", str(PLIST_PATH)],  # noqa: S607
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        # If already loaded, try bootout first then re-bootstrap
        if "already loaded" in (exc.stderr or "").lower() or exc.returncode == 37:
            logger.info("daemon_already_loaded_reloading")
            _bootout_gracefully(uid)
            try:
                subprocess.run(  # noqa: S603
                    ["launchctl", "bootstrap", f"gui/{uid}", str(PLIST_PATH)],  # noqa: S607
                    check=True,
                    capture_output=True,
                    text=True,
                )
            except subprocess.CalledProcessError as retry_exc:
                err_console.print(
                    f"[bold red]Error:[/bold red] launchctl re-bootstrap failed: "
                    f"{retry_exc.stderr}"
                )
                raise typer.Exit(code=1) from None
        else:
            err_console.print(
                f"[bold red]Error:[/bold red] launchctl bootstrap failed: {exc.stderr}"
            )
            raise typer.Exit(code=1) from None

    console.print(f"[green]Daemon installed and loaded.[/green] Plist: {PLIST_PATH}")
    console.print(f"[dim]Logs: {LOG_DIR}[/dim]")


def _find_project_dir() -> Path | None:
    """Walk up from this file to find the project root (contains pyproject.toml)."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return None


# ---------------------------------------------------------------------------
# daemon uninstall
# ---------------------------------------------------------------------------


@daemon_app.command("uninstall")
def uninstall() -> None:
    """Unload and remove the Verdis LaunchAgent plist."""
    uid = _get_uid()

    _bootout_gracefully(uid)

    if PLIST_PATH.exists():
        PLIST_PATH.unlink()
        console.print(f"[green]Plist removed:[/green] {PLIST_PATH}")
    else:
        console.print("[dim]Plist file not found (already removed).[/dim]")

    console.print("[green]Daemon uninstalled.[/green]")


def _bootout_gracefully(uid: int) -> None:
    """Run launchctl bootout, handling 'not loaded' gracefully."""
    try:
        subprocess.run(  # noqa: S603
            ["launchctl", "bootout", f"gui/{uid}", str(PLIST_PATH)],  # noqa: S607
            check=True,
            capture_output=True,
            text=True,
        )
        logger.info("daemon_booted_out")
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr or ""
        # "not loaded" or "could not find" are expected when not running
        if "not loaded" in stderr.lower() or "could not find" in stderr.lower():
            logger.info("daemon_not_loaded_nothing_to_bootout")
        else:
            logger.warning("bootout_error", stderr=stderr, returncode=exc.returncode)


# ---------------------------------------------------------------------------
# daemon status
# ---------------------------------------------------------------------------


@daemon_app.command("status")
def status() -> None:
    """Check whether the Verdis daemon is loaded and running."""
    if not PLIST_PATH.exists():
        console.print("[yellow]not-installed[/yellow] — plist not found")
        raise typer.Exit(code=0)

    uid = _get_uid()
    try:
        result = subprocess.run(  # noqa: S603
            ["launchctl", "print", f"gui/{uid}/{LABEL}"],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        console.print("[yellow]unknown[/yellow] — launchctl not available")
        raise typer.Exit(code=1) from None

    if result.returncode == 0:
        # Check if the process is actually running
        stdout = result.stdout or ""
        if "pid = " in stdout.lower() or "state = running" in stdout.lower():
            console.print("[green]running[/green]")
        else:
            console.print("[yellow]stopped[/yellow] — loaded but not running")
    else:
        console.print("[yellow]not-installed[/yellow] — service not loaded")

    raise typer.Exit(code=0)


# ---------------------------------------------------------------------------
# daemon run
# ---------------------------------------------------------------------------


@daemon_app.command("run")
def run(
    trace: bool = typer.Option(
        False,
        "--trace",
        help="Enable OpenTelemetry tracing (export to Jaeger at localhost:4317).",
    ),
) -> None:
    """Run the Verdis daemon (invoked by launchd)."""
    from verdis.scheduler.runner import DaemonRunner

    logger.info("daemon_run_starting", pid=os.getpid(), tracing=trace)
    asyncio.run(DaemonRunner(enable_tracing=trace).run())
