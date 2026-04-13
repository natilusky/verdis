# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownParameterType=false, reportMissingTypeArgument=false
"""Verdis stats CLI command: show analysis statistics."""

from __future__ import annotations

import asyncio
from pathlib import Path

import structlog
from rich.console import Console
from rich.table import Table

from verdis.db.engine import DEFAULT_DB_PATH

console = Console()
err_console = Console(stderr=True)
logger = structlog.get_logger(__name__)


def stats() -> None:
    """Show Verdis analysis statistics."""
    asyncio.run(_show_stats())


async def _show_stats() -> None:
    """Async implementation of stats display."""
    from sqlalchemy import func, select

    from verdis.db.engine import get_engine, get_session_factory, init_db
    from verdis.db.models import AnalysisSession, SessionStatus

    engine = get_engine()
    await init_db(engine)
    session_factory = get_session_factory(engine)

    async with session_factory() as session:
        # Total sessions
        total_stmt = select(func.count(AnalysisSession.id))
        total_result = await session.execute(total_stmt)
        total_count = total_result.scalar() or 0

        # Completed sessions
        completed_stmt = select(func.count(AnalysisSession.id)).where(
            AnalysisSession.status == SessionStatus.COMPLETED
        )
        completed_result = await session.execute(completed_stmt)
        completed_count = completed_result.scalar() or 0

        # Failed sessions
        failed_stmt = select(func.count(AnalysisSession.id)).where(
            AnalysisSession.status == SessionStatus.FAILED
        )
        failed_result = await session.execute(failed_stmt)
        failed_count = failed_result.scalar() or 0

        # Average duration (completed only)
        avg_stmt = select(func.avg(AnalysisSession.duration_seconds)).where(
            AnalysisSession.status == SessionStatus.COMPLETED
        )
        avg_result = await session.execute(avg_stmt)
        avg_duration = avg_result.scalar() or 0.0

        # Total findings
        findings_stmt = select(func.sum(AnalysisSession.findings_count)).where(
            AnalysisSession.status == SessionStatus.COMPLETED
        )
        findings_result = await session.execute(findings_stmt)
        total_findings = findings_result.scalar() or 0

    await engine.dispose()

    # --- Analysis stats table ---
    analysis_table = Table(
        title="[bold]Analysis Statistics[/bold]",
        show_header=True,
        header_style="bold",
    )
    analysis_table.add_column("Metric", style="cyan", no_wrap=True)
    analysis_table.add_column("Value", justify="right")

    analysis_table.add_row("Total analyses", str(total_count))
    analysis_table.add_row("Completed", str(completed_count))
    analysis_table.add_row("Failed", str(failed_count))

    if total_count > 0:
        success_rate = (completed_count / total_count) * 100
        analysis_table.add_row("Success rate", f"{success_rate:.1f}%")
    else:
        analysis_table.add_row("Success rate", "N/A")

    analysis_table.add_row("Avg duration", f"{avg_duration:.1f}s")
    analysis_table.add_row("Total findings", str(total_findings))

    console.print(analysis_table)
    console.print()

    # --- Disk usage table ---
    disk_table = Table(
        title="[bold]Disk Usage[/bold]",
        show_header=True,
        header_style="bold",
    )
    disk_table.add_column("Resource", style="cyan", no_wrap=True)
    disk_table.add_column("Size", justify="right")

    db_path = DEFAULT_DB_PATH
    if db_path.exists():
        db_size = db_path.stat().st_size
        disk_table.add_row("Database", _format_size(db_size))
    else:
        disk_table.add_row("Database", "[dim]not found[/dim]")

    logs_dir = Path.home() / ".verdis" / "logs"
    if logs_dir.exists():
        log_size = sum(f.stat().st_size for f in logs_dir.rglob("*") if f.is_file())
        disk_table.add_row("Logs", _format_size(log_size))
    else:
        disk_table.add_row("Logs", "[dim]no logs[/dim]")

    console.print(disk_table)


def _format_size(size_bytes: int) -> str:
    """Format byte count as human-readable string.

    Args:
        size_bytes: Size in bytes.

    Returns:
        Human-readable size string (e.g., "1.2 MB").
    """
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024**2:
        return f"{size_bytes / 1024:.1f} KB"
    if size_bytes < 1024**3:
        return f"{size_bytes / 1024**2:.1f} MB"
    return f"{size_bytes / 1024**3:.1f} GB"
