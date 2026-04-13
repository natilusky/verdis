# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false
"""Verdis schedule CLI sub-commands: add, list, remove."""

from __future__ import annotations

import asyncio
from pathlib import Path  # noqa: TCH003 — used at runtime by Typer
from typing import Annotated

import structlog
import typer
from rich.console import Console
from rich.table import Table

from verdis.scheduler.scheduler import VerdisScheduler

schedule_app = typer.Typer(
    name="schedule",
    help="Manage scheduled analysis jobs.",
    no_args_is_help=True,
)

console = Console()
err_console = Console(stderr=True)
logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_scheduler() -> VerdisScheduler:
    """Create and start a VerdisScheduler for CLI use."""
    scheduler = VerdisScheduler()
    await scheduler.start()
    return scheduler


# ---------------------------------------------------------------------------
# schedule add
# ---------------------------------------------------------------------------


@schedule_app.command("add")
def add(
    project_path: Annotated[
        Path,
        typer.Argument(
            help="Path to the project to analyse.",
        ),
    ],
    cron_expr: Annotated[
        str | None,
        typer.Option("--cron", "-c", help="Cron expression (5-field), e.g. '0 2 * * *'."),
    ] = None,
    on_idle: Annotated[
        bool,
        typer.Option("--on-idle", help="Schedule as idle-triggered instead of cron."),
    ] = False,
) -> None:
    """Add a scheduled analysis job (cron or idle-triggered).

    Examples:
        verdis schedule add ~/project --cron "0 2 * * *"
        verdis schedule add ~/project --on-idle
    """
    resolved = project_path.resolve()
    if not resolved.exists():
        err_console.print(f"[bold red]Error:[/bold red] Path does not exist: {resolved}")
        raise typer.Exit(code=1)

    if on_idle and cron_expr is not None:
        err_console.print("[bold red]Error:[/bold red] Cannot specify both --cron and --on-idle.")
        raise typer.Exit(code=1)

    if not on_idle and cron_expr is None:
        err_console.print("[bold red]Error:[/bold red] Provide --cron <expr> or use --on-idle.")
        raise typer.Exit(code=1)

    asyncio.run(_add_job(cron_expr=cron_expr, project_path=str(resolved), on_idle=on_idle))


async def _add_job(
    *,
    cron_expr: str | None,
    project_path: str,
    on_idle: bool,
) -> None:
    """Async implementation of the add command."""
    scheduler = await _get_scheduler()
    try:
        if on_idle:
            job_id = scheduler.add_idle_job(project_path)
            console.print(f"[green]Idle job added:[/green] {job_id}")
        else:
            if cron_expr is None:  # pragma: no cover — guarded by CLI validation above
                msg = "cron_expr is required when --on-idle is not set"
                raise typer.BadParameter(msg)
            job_id = scheduler.add_cron_job(cron_expr, project_path)
            console.print(f"[green]Cron job added:[/green] {job_id}")
        logger.info("schedule_add", job_id=job_id, on_idle=on_idle)
    finally:
        await scheduler.shutdown(wait=False)


# ---------------------------------------------------------------------------
# schedule list
# ---------------------------------------------------------------------------


@schedule_app.command("list")
def list_jobs() -> None:
    """Show all scheduled jobs with status."""
    asyncio.run(_list_jobs())


async def _list_jobs() -> None:
    """Async implementation of the list command."""
    scheduler = await _get_scheduler()
    try:
        jobs = scheduler.list_jobs()
    finally:
        await scheduler.shutdown(wait=False)

    if not jobs:
        console.print("[dim]No scheduled jobs.[/dim]")
        return

    table = Table(title="Scheduled Jobs", show_header=True, header_style="bold")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Type", no_wrap=True)
    table.add_column("Project")
    table.add_column("Next Run")
    table.add_column("Status")

    for job in jobs:
        job_id: str = job["id"]
        job_type = "idle" if job_id.startswith("idle-") else "cron"
        next_run = job.get("next_run_time") or "N/A"
        status = "active" if job.get("next_run_time") else "paused"
        # Extract project from the trigger description or name
        name = job.get("name", "")
        table.add_row(job_id, job_type, name, str(next_run), status)

    console.print(table)


# ---------------------------------------------------------------------------
# schedule remove
# ---------------------------------------------------------------------------


@schedule_app.command("remove")
def remove(
    job_id: Annotated[
        str,
        typer.Argument(help="ID of the job to remove."),
    ],
) -> None:
    """Remove a scheduled job by ID."""
    asyncio.run(_remove_job(job_id))


async def _remove_job(job_id: str) -> None:
    """Async implementation of the remove command."""
    scheduler = await _get_scheduler()
    try:
        removed = scheduler.remove_job(job_id)
    finally:
        await scheduler.shutdown(wait=False)

    if removed:
        console.print(f"[green]Job removed:[/green] {job_id}")
    else:
        err_console.print(f"[bold red]Error:[/bold red] Job not found: {job_id}")
        raise typer.Exit(code=1)
