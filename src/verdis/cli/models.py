# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
"""Verdis model management CLI sub-commands: list, check."""

from __future__ import annotations

import asyncio

import structlog
import typer
from rich.console import Console
from rich.table import Table

from verdis.config.settings import VerdisConfig
from verdis.llm.ollama_client import OllamaClient, OllamaConnectionError

models_app = typer.Typer(
    name="models",
    help="Manage Ollama models used by Verdis.",
    no_args_is_help=True,
)

console = Console()
err_console = Console(stderr=True)
logger = structlog.get_logger(__name__)


@models_app.command("list")
def list_models() -> None:
    """Show all installed Ollama models with sizes."""
    asyncio.run(_list_models())


async def _list_models() -> None:
    """Async implementation of model listing."""
    client = OllamaClient()
    try:
        models = await client.list_models()
    except OllamaConnectionError:
        err_console.print(
            "[bold red]Error:[/bold red] Cannot connect to Ollama. "
            "Start it with: [bold]ollama serve[/bold]"
        )
        raise typer.Exit(code=1) from None
    finally:
        await client.close()

    if not models:
        console.print("[yellow]No models installed.[/yellow]")
        return

    table = Table(
        title="[bold]Installed Ollama Models[/bold]",
        show_header=True,
        header_style="bold",
    )
    table.add_column("Model", style="cyan", no_wrap=True)
    table.add_column("Size", justify="right")
    table.add_column("Modified", style="dim")

    for model in models:
        size_str = f"{model.size_gb:.1f} GB" if model.size >= 1024**3 else f"{model.size} B"
        table.add_row(model.name, size_str, model.modified_at[:10] if model.modified_at else "")

    console.print(table)
    console.print(f"\n[dim]{len(models)} model(s) installed.[/dim]")


@models_app.command("check")
def check_models() -> None:
    """Verify that configured models are pulled in Ollama."""
    asyncio.run(_check_models())


async def _check_models() -> None:
    """Async implementation of model check."""
    cfg = VerdisConfig()
    required_models = [cfg.models.default_model, cfg.models.fallback_model]

    client = OllamaClient()
    try:
        installed = await client.list_models()
    except OllamaConnectionError:
        err_console.print(
            "[bold red]Error:[/bold red] Cannot connect to Ollama. "
            "Start it with: [bold]ollama serve[/bold]"
        )
        raise typer.Exit(code=1) from None
    finally:
        await client.close()

    installed_names = {m.name for m in installed}

    table = Table(
        title="[bold]Model Status[/bold]",
        show_header=True,
        header_style="bold",
    )
    table.add_column("Model", style="cyan", no_wrap=True)
    table.add_column("Status")
    table.add_column("Role", style="dim")

    missing: list[str] = []
    roles = {cfg.models.default_model: "default", cfg.models.fallback_model: "fallback"}

    for model_name in required_models:
        role = roles.get(model_name, "")
        # Check exact match or prefix match (e.g., "qwen2.5-coder:14b" in "qwen2.5-coder:14b")
        found = any(m == model_name or m.startswith(model_name) for m in installed_names)
        if found:
            table.add_row(model_name, "[green]installed[/green]", role)
        else:
            table.add_row(model_name, "[red]missing[/red]", role)
            missing.append(model_name)

    console.print(table)

    if missing:
        console.print(f"\n[yellow]{len(missing)} model(s) missing.[/yellow]")
        for model_name in missing:
            if typer.confirm(f"Pull '{model_name}' now?", default=False):
                console.print(f"[dim]Run: ollama pull {model_name}[/dim]")
                _pull_model(model_name)
    else:
        console.print("\n[green]All configured models are installed.[/green]")


def _pull_model(model_name: str) -> None:
    """Pull a model using the ollama CLI.

    Args:
        model_name: Name of the model to pull.
    """
    import subprocess

    try:
        result = subprocess.run(
            ["ollama", "pull", model_name],  # noqa: S607
            check=True,
            capture_output=False,
        )
        if result.returncode == 0:
            console.print(f"[green]Successfully pulled {model_name}.[/green]")
    except FileNotFoundError:
        err_console.print(
            "[bold red]Error:[/bold red] 'ollama' command not found. "
            "Install Ollama from https://ollama.ai"
        )
    except subprocess.CalledProcessError:
        err_console.print(f"[bold red]Error:[/bold red] Failed to pull '{model_name}'.")
