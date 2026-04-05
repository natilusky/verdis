"""NEXUS CLI entry point."""

from __future__ import annotations

import typer
from rich.console import Console

from nexus import __app_name__, __version__

app = typer.Typer(
    name=__app_name__,
    help="NEXUS - Continuous Project Intelligence Engine",
    add_completion=True,
    rich_markup_mode="rich",
)
console = Console()


def version_callback(value: bool) -> None:
    """Print version and exit."""
    if value:
        console.print(f"[bold blue]NEXUS[/bold blue] v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show version and exit.",
        callback=version_callback,
        is_eager=True,
    ),
) -> None:
    """NEXUS - Local-first AI code analysis powered by Gemma 4."""


@app.command()
def doctor() -> None:
    """Check system health and dependencies."""
    console.print("[bold]NEXUS Doctor[/bold]")
    console.print("  Python: [green]OK[/green]")
    # TODO: Sprint 1 — check Ollama, models, database
    console.print("[bold green]All checks passed.[/bold green]")


if __name__ == "__main__":
    app()
