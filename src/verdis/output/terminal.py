# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false
"""Rich terminal output formatter for Verdis findings."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from verdis.output.constants import (
    CONFIDENCE_BADGES,
    SEVERITY_COLORS,
    SEVERITY_ORDER,
)

if TYPE_CHECKING:
    from verdis.models.finding import Finding
    from verdis.models.profile import ProjectProfile


def format_findings(findings: list[Finding], console: Console | None = None) -> None:
    """Display findings in the terminal with Rich formatting.

    Args:
        findings: List of Finding objects to display.
        console: Optional Rich console (creates one if not provided).
    """
    if console is None:
        console = Console()

    if not findings:
        console.print("[dim]No findings.[/dim]")
        return

    # Summary header
    severity_counts: dict[str, int] = {}
    for f in findings:
        severity_counts[f.severity] = severity_counts.get(f.severity, 0) + 1

    summary_parts = []
    for sev in SEVERITY_ORDER:
        count = severity_counts.get(sev, 0)
        if count > 0:
            color = SEVERITY_COLORS.get(sev, "white")
            summary_parts.append(f"[{color}]{sev}: {count}[/{color}]")

    console.print()
    console.print(
        Panel(
            " | ".join(summary_parts),
            title="[bold]Verdis Analysis Results[/bold]",
            subtitle=f"{len(findings)} findings",
        )
    )

    # Group by file
    by_file: dict[str, list[Finding]] = {}
    for f in findings:
        by_file.setdefault(f.file_path, []).append(f)

    for file_path, file_findings in by_file.items():
        console.print(f"\n[bold cyan]{file_path}[/bold cyan]")

        table = Table(show_header=True, header_style="bold")
        table.add_column("Line", style="dim", width=8)
        table.add_column("Severity", width=10)
        table.add_column("Title", min_width=30)
        table.add_column("Confidence", width=12)
        table.add_column("Rule", width=8)

        for f in sorted(file_findings, key=lambda x: x.line_start):
            sev_color = SEVERITY_COLORS.get(f.severity, "white")
            conf_badge = CONFIDENCE_BADGES.get(f.confidence, f.confidence)

            table.add_row(
                f"L{f.line_start}-{f.line_end}",
                Text(f.severity, style=sev_color),
                f.title,
                conf_badge,
                f.rule_id,
            )

        console.print(table)

        # Details
        for f in sorted(file_findings, key=lambda x: x.line_start):
            sev_color = SEVERITY_COLORS.get(f.severity, "white")
            console.print(
                f"\n  [{sev_color}]{f.severity}[/{sev_color}] "
                f"[bold]{f.title}[/bold] (L{f.line_start}-{f.line_end})"
            )
            console.print(f"  {f.description}")
            if f.suggestion:
                console.print(f"  [green]Suggestion:[/green] {f.suggestion}")

    console.print()


def format_project_profile(profile: ProjectProfile, console: Console | None = None) -> None:
    """Display a project profile card.

    Args:
        profile: ProjectProfile to display.
        console: Optional Rich console.
    """
    if console is None:
        console = Console()

    # Language breakdown
    lang_parts = []
    for lang, count in profile.languages.items():
        lang_parts.append(f"{lang}: {count} files")

    content = (
        f"[bold]Path:[/bold] {profile.path}\n"
        f"[bold]Files:[/bold] {profile.file_count} "
        f"({profile.total_lines:,} lines)\n"
        f"[bold]Languages:[/bold] {', '.join(lang_parts) or 'None detected'}\n"
        f"[bold]Dependencies:[/bold] {len(profile.dependencies)} packages\n"
        f"[bold]Frameworks:[/bold] {', '.join(profile.frameworks) or 'None detected'}"
    )

    console.print()
    console.print(
        Panel(
            content,
            title=f"[bold blue]{profile.name}[/bold blue]",
            subtitle="Project Profile",
        )
    )
    console.print()
