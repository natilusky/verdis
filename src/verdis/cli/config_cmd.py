# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false
"""Verdis config CLI sub-commands: show, init, validate."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Annotated, Any

import structlog
import tomlkit
import typer
from pydantic import ValidationError
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from verdis.config.defaults import DEFAULT_TOML_TEMPLATE
from verdis.config.settings import VerdisConfig

config_app = typer.Typer(
    name="config",
    help="Manage Verdis configuration.",
    no_args_is_help=True,
)

console = Console()
err_console = Console(stderr=True)
logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# config show
# ---------------------------------------------------------------------------


@config_app.command("show")
def show(
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Output as JSON."),
    ] = False,
    as_toml: Annotated[
        bool,
        typer.Option("--toml", help="Output as TOML."),
    ] = False,
) -> None:
    """Display the active Verdis configuration."""
    cfg = VerdisConfig()

    data: dict[str, Any] = cfg.model_dump(mode="json")

    # Mask secrets
    if data.get("notifications", {}).get("slack_webhook") is not None:
        data["notifications"]["slack_webhook"] = "***"

    if as_json:
        console.print(json.dumps(data, indent=2, default=str))
        return

    if as_toml:
        doc = tomlkit.document()
        for section_name, section_data in data.items():
            if isinstance(section_data, dict):
                table = tomlkit.table()
                for k, v in section_data.items():
                    if v is not None:
                        table.add(k, v)
                doc.add(section_name, table)
            elif section_data is not None:
                doc.add(section_name, section_data)
        # Use markup=False so Rich doesn't interpret [section] as markup tags
        console.print(tomlkit.dumps(doc), markup=False, highlight=False)
        return

    # Default: Rich table per section
    for section_name, section_data in data.items():
        if not isinstance(section_data, dict):
            continue
        tbl = Table(
            title=f"[bold]{section_name}[/bold]",
            show_header=True,
            header_style="bold",
        )
        tbl.add_column("Key", style="cyan", no_wrap=True)
        tbl.add_column("Value")
        for key, value in section_data.items():
            display_value = str(value)
            if section_name == "notifications" and key == "slack_webhook" and value is not None:
                display_value = "***"
            tbl.add_row(key, display_value)
        console.print(tbl)
        console.print()


# ---------------------------------------------------------------------------
# config init
# ---------------------------------------------------------------------------


@config_app.command("init")
def init(
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite existing .verdis.toml."),
    ] = False,
) -> None:
    """Create a default .verdis.toml in the current directory."""
    target = Path.cwd() / ".verdis.toml"

    if target.exists() and not force:
        err_console.print(
            f"[bold red]Error:[/bold red] {target} already exists. "
            "Use [bold]--force[/bold] to overwrite."
        )
        raise typer.Exit(code=1)

    target.write_text(DEFAULT_TOML_TEMPLATE, encoding="utf-8")
    console.print(f"[green]Created[/green] {target}")
    logger.info("config_init", path=str(target), force=force)


# ---------------------------------------------------------------------------
# config validate
# ---------------------------------------------------------------------------


@config_app.command("validate")
def validate(
    file: Annotated[
        Path | None,
        typer.Option("--file", "-f", help="Path to TOML config file to validate."),
    ] = None,
) -> None:
    """Validate a Verdis configuration file."""
    target = file or (Path.cwd() / ".verdis.toml")

    # 1. Check file exists
    if not target.exists():
        err_console.print(f"[bold red]Error:[/bold red] File not found: {target}")
        raise typer.Exit(code=1)

    raw = target.read_text(encoding="utf-8")

    # 2. Parse TOML syntax
    try:
        data = tomllib.loads(raw)
    except tomllib.TOMLDecodeError as exc:
        err_console.print(
            Panel(
                f"[bold red]TOML parse error:[/bold red]\n{exc}",
                title="Config Validation Failed",
                border_style="red",
            )
        )
        raise typer.Exit(code=1) from exc

    # 3. Validate with VerdisConfig schema
    try:
        VerdisConfig.model_validate(data)
    except ValidationError as exc:
        err_console.print(
            Panel(
                f"[bold red]Validation errors:[/bold red]\n{exc}",
                title="Config Validation Failed",
                border_style="red",
            )
        )
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Config is valid:[/green] {target}")
    logger.info("config_validate_ok", path=str(target))
