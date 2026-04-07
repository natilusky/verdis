"""Verdis doctor command — system health diagnostics."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from verdis import __version__
from verdis.cli.doctor_checks import CheckResult, CheckStatus, HealthCheck, get_all_checks

err_console = Console(stderr=True)
console = Console()

STATUS_ICONS = {
    CheckStatus.PASS: "[bold green]\u2713[/bold green]",
    CheckStatus.WARN: "[bold yellow]\u26a0[/bold yellow]",
    CheckStatus.FAIL: "[bold red]\u2717[/bold red]",
}


def doctor(
    as_json: Annotated[bool, typer.Option("--json", help="Output as JSON.")] = False,
    thorough: Annotated[
        bool, typer.Option("--thorough", help="Run full integrity checks.")
    ] = False,
    fix: Annotated[bool, typer.Option("--fix", help="Attempt auto-repair.")] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip fix confirmations.")] = False,
) -> None:
    """Check system health and dependencies."""
    checks = get_all_checks(thorough=thorough)
    results = asyncio.run(_run_checks(checks))

    if as_json:
        _output_json(results)
    else:
        _output_table(results)

    has_fail = any(r.status == CheckStatus.FAIL for r in results)
    has_warn = any(r.status == CheckStatus.WARN for r in results)

    if fix and (has_fail or has_warn):
        err_console.print("\n[bold]Auto-fix is not yet implemented.[/bold]")
        err_console.print("Run the suggested commands manually.")

    if has_fail:
        raise typer.Exit(code=1)
    if has_warn:
        raise typer.Exit(code=2)


async def _run_checks(checks: list[HealthCheck]) -> list[CheckResult]:
    results: list[CheckResult] = []
    for check in checks:
        start = time.monotonic()
        result = await check.run()
        if result.details is None:
            result.details = {}
        result.details["duration_ms"] = round((time.monotonic() - start) * 1000)
        results.append(result)
    return results


def _output_table(results: list[CheckResult]) -> None:
    console.print(f"\n[bold blue]Verdis Doctor[/bold blue] v{__version__}\n")
    table = Table(show_lines=False, pad_edge=False)
    table.add_column("", width=3)
    table.add_column("Check", style="bold")
    table.add_column("Status")
    table.add_column("Fix", style="dim")

    current_category = ""
    for r in results:
        if r.category != current_category:
            current_category = r.category
            table.add_row("", f"[bold underline]{current_category}[/bold underline]", "", "")
        icon = STATUS_ICONS.get(r.status, "?")
        table.add_row(icon, r.name, r.message, r.fix or "")

    console.print(table)
    passes = sum(1 for r in results if r.status == CheckStatus.PASS)
    warns = sum(1 for r in results if r.status == CheckStatus.WARN)
    fails = sum(1 for r in results if r.status == CheckStatus.FAIL)
    summary = f"\n[bold]{passes} passed[/bold]"
    if warns:
        summary += f", [yellow]{warns} warnings[/yellow]"
    if fails:
        summary += f", [red]{fails} failures[/red]"
    console.print(summary)


def _output_json(results: list[CheckResult]) -> None:
    has_fail = any(r.status == CheckStatus.FAIL for r in results)
    has_warn = any(r.status == CheckStatus.WARN for r in results)
    overall = "fail" if has_fail else ("warn" if has_warn else "pass")
    data = {
        "verdis_version": __version__,
        "timestamp": datetime.now(tz=UTC).isoformat(),
        "overall_status": overall,
        "checks": [
            {
                "name": r.name,
                "category": r.category,
                "status": r.status.value,
                "message": r.message,
                "fix": r.fix or None,
                "details": r.details,
            }
            for r in results
        ],
    }
    console.print(json.dumps(data, indent=2, default=str))
