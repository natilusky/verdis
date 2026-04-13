# pyright: reportArgumentType=false, reportUnknownMemberType=false, reportUnnecessaryComparison=false
"""Verdis CLI entry point."""

from __future__ import annotations

import asyncio
import signal
import time
from pathlib import Path
from typing import Annotated

import structlog
import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from verdis import __app_name__, __version__

app = typer.Typer(
    name=__app_name__,
    help="Verdis - Continuous Project Intelligence Engine",
    add_completion=True,
    rich_markup_mode="rich",
)
console = Console()
err_console = Console(stderr=True)
logger = structlog.get_logger(__name__)

# Typer documented pattern for sharing state between callback and subcommands
state: dict[str, bool] = {"quiet": False, "verbose": False}

from verdis.cli.config_cmd import config_app  # noqa: E402
from verdis.cli.daemon import daemon_app  # noqa: E402
from verdis.cli.doctor_cmd import doctor as doctor_command  # noqa: E402
from verdis.cli.models import models_app  # noqa: E402
from verdis.cli.schedule import schedule_app  # noqa: E402
from verdis.cli.stats import stats as stats_command  # noqa: E402

app.add_typer(config_app, name="config")
app.add_typer(daemon_app, name="daemon")
app.add_typer(models_app, name="models")
app.add_typer(schedule_app, name="schedule")
app.command(name="doctor")(doctor_command)
app.command(name="stats")(stats_command)

# ---------------------------------------------------------------------------
# Signal handling for graceful cancel
# ---------------------------------------------------------------------------
_cancel_requested = False


def _handle_sigint(signum: int, frame: object) -> None:  # noqa: ARG001
    global _cancel_requested  # noqa: PLW0603
    _cancel_requested = True


signal.signal(signal.SIGINT, _handle_sigint)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_prompts_dir() -> Path:
    """Locate the prompts directory relative to the package root.

    Raises:
        FileNotFoundError: If prompts directory cannot be found.

    Returns:
        Path to the prompts directory.
    """
    # Walk up from this file to find the project root (contains 'prompts/')
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "prompts"
        if candidate.is_dir():
            return candidate
    msg = "Could not locate prompts directory. Run from the Verdis project root."
    raise FileNotFoundError(msg)


# ---------------------------------------------------------------------------
# Version callback
# ---------------------------------------------------------------------------


def version_callback(value: bool) -> None:
    """Print version and exit."""
    if value:
        console.print(f"[bold blue]Verdis[/bold blue] v{__version__}")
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
    quiet: bool = typer.Option(
        False,
        "--quiet",
        "-q",
        help="Suppress non-critical output.",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        help="Increase logging detail.",
    ),
    no_color: bool = typer.Option(
        False,
        "--no-color",
        help="Disable colored output.",
    ),
) -> None:
    """Verdis - Local-first AI code analysis powered by Qwen 2.5 Coder."""
    state["quiet"] = quiet
    state["verbose"] = verbose

    # Reset console state from previous invocations (important for testing)
    console.quiet = False
    err_console.quiet = False
    console.no_color = False
    err_console.no_color = False

    if no_color:
        console.no_color = True
        err_console.no_color = True

    if quiet:
        console.quiet = True  # Rich Console suppresses all output when quiet=True
        err_console.quiet = True

    if verbose:
        structlog.configure(
            wrapper_class=structlog.make_filtering_bound_logger(0),  # DEBUG
        )
    elif quiet:
        structlog.configure(
            wrapper_class=structlog.make_filtering_bound_logger(30),  # WARNING
        )


# ---------------------------------------------------------------------------
# review command
# ---------------------------------------------------------------------------


@app.command()
def review(
    path: Annotated[
        Path,
        typer.Argument(
            help="File or directory to analyze.",
            exists=True,
        ),
    ],
    model: Annotated[
        str,
        typer.Option(
            "--model",
            "-m",
            help="Ollama model name to use.",
        ),
    ] = "",
    output: Annotated[
        str,
        typer.Option(
            "--output",
            "-o",
            help="Output format: terminal, json, markdown, sarif.",
        ),
    ] = "terminal",
    output_file: Annotated[
        Path | None,
        typer.Option(
            "--output-file",
            "-f",
            help="Write output to this file (required for json/markdown/sarif).",
        ),
    ] = None,
    offline: Annotated[
        bool,
        typer.Option(
            "--offline",
            help="Skip Ollama health check (for testing/dry-run).",
        ),
    ] = False,
    agents: Annotated[
        str | None,
        typer.Option(
            "--agents",
            help="Run specific agents (cto, secops, qa). Comma-separated. Default: all.",
        ),
    ] = None,
    single_agent: Annotated[
        bool,
        typer.Option(
            "--single-agent",
            help="Run only CTO Advisor for quick analysis (fastest mode).",
        ),
    ] = False,
    fast: bool = typer.Option(False, "--fast", help="Fast mode: skip self-consistency (1 pass)"),
    strict: bool = typer.Option(
        False, "--strict", help="Strict mode: 5 passes, all layers, low threshold"
    ),
    passes: int = typer.Option(
        3, "--passes", "-p", help="Number of self-consistency passes (1-10)", min=1, max=10
    ),
    min_confidence: float = typer.Option(
        0.25, "--min-confidence", help="Minimum confidence threshold (0.0-1.0)"
    ),
    trace: bool = typer.Option(
        False, "--trace", help="Enable OpenTelemetry tracing (export to Jaeger at localhost:4317)"
    ),
) -> None:
    """Analyze a file or directory with the Verdis multi-agent system."""
    # Resolve hallucination mitigation mode
    if fast:
        passes = 1
        min_confidence = 0.15
    elif strict:
        passes = 5
        min_confidence = 0.4

    asyncio.run(
        _run_review(
            path=path,
            model=model,
            output=output,
            output_file=output_file,
            offline=offline,
            agents=agents,
            single_agent=single_agent,
            passes=passes,
            min_confidence=min_confidence,
            trace=trace,
        )
    )


# ---------------------------------------------------------------------------
# _run_review async implementation
# ---------------------------------------------------------------------------


async def _run_review(
    path: Path,
    model: str,
    output: str,
    output_file: Path | None,
    offline: bool,
    agents: str | None = None,
    single_agent: bool = False,
    passes: int = 3,
    min_confidence: float = 0.25,
    trace: bool = False,
) -> None:
    """Async implementation of the review command."""
    global _cancel_requested  # noqa: PLW0603
    _cancel_requested = False

    # Optional OTel tracing to local Jaeger
    tracing_cleanup = None
    if trace:
        from verdis.observability.tracing import (
            instrument_httpx,
            instrument_sqlalchemy,
            setup_tracing,
        )

        tracing_cleanup = setup_tracing()
        instrument_httpx()
        console.print("[dim]Tracing enabled → Jaeger at localhost:16686[/dim]")

    from verdis.db.engine import get_engine, get_session_factory, init_db
    from verdis.db.repos.project_repo import ProjectRepository
    from verdis.db.repos.session_repo import SessionRepository
    from verdis.db.repos.sqlite_store import SQLiteFindingsStore
    from verdis.llm.inference import InferenceEngine
    from verdis.llm.ollama_client import OllamaClient
    from verdis.models.finding import Finding  # noqa: TCH001
    from verdis.utils.file_handler import detect_language, read_directory, read_file

    start_time = time.monotonic()

    # --- DB setup ---
    engine = get_engine()
    await init_db(engine)
    session_factory = get_session_factory(engine)

    if trace and tracing_cleanup is not None:
        from verdis.observability.tracing import instrument_sqlalchemy

        instrument_sqlalchemy(engine)
    project_repo = ProjectRepository(session_factory)
    session_repo = SessionRepository(session_factory)
    findings_store = SQLiteFindingsStore(session_factory)

    # --- LLM setup ---
    client = OllamaClient()
    engine_llm = InferenceEngine(client, default_model=model) if model else InferenceEngine(client)

    if not offline:
        console.print("[dim]Checking Ollama...[/dim]")
        if not await engine_llm.is_ready():
            console.print(
                "[bold red]Error:[/bold red] Ollama is not running or no models are available. "
                "Start it with: [bold]ollama serve[/bold]"
            )
            raise typer.Exit(code=1)

    # --- Multi-agent setup ---
    from verdis.agents.crew import VerdisCrew, parse_agent_names
    from verdis.agents.runner import AgentContext

    agent_names: list[str]
    if single_agent:
        agent_names = ["cto"]
    elif agents is not None:
        try:
            agent_names = parse_agent_names(agents)
        except ValueError as e:
            console.print(f"[bold red]Error:[/bold red] {e}")
            raise typer.Exit(code=1) from None
    else:
        agent_names = ["cto", "secops", "qa"]

    # Build agents
    try:
        prompts_dir = _get_prompts_dir()
    except FileNotFoundError as e:
        console.print(f"[bold red]Error:[/bold red] {e}")
        raise typer.Exit(code=1) from None

    from verdis.agents.cto import CTOAdvisor
    from verdis.agents.qa import QAAdvisor
    from verdis.agents.secops import SecOpsAdvisor

    agent_registry = {
        "cto": lambda: CTOAdvisor(engine_llm, prompts_dir),
        "secops": lambda: SecOpsAdvisor(engine_llm, prompts_dir),
        "qa": lambda: QAAdvisor(engine_llm, prompts_dir),
    }

    active_agents = [agent_registry[name]() for name in agent_names]

    crew = VerdisCrew(agents=active_agents)
    console.print(f"[dim]Agents: {', '.join(a.name for a in active_agents)}[/dim]")

    # --- Load files ---
    resolved = path.resolve()
    if resolved.is_dir():
        files = read_directory(resolved)
    else:
        try:
            content = read_file(resolved)
            files = [(str(resolved), content)]
        except (FileNotFoundError, ValueError) as e:
            console.print(f"[bold red]Error reading file:[/bold red] {e}")
            raise typer.Exit(code=1) from None

    if not files:
        console.print("[yellow]No supported source files found.[/yellow]")
        raise typer.Exit(code=0)

    # --- Project/session records ---
    project_name = resolved.name if resolved.is_dir() else resolved.parent.name
    project_id = await project_repo.save_project(
        name=project_name,
        path=str(resolved),
        file_count=len(files),
    )
    analysis_session_id: str | None = await session_repo.create_session(project_id)

    console.print(
        f"\n[bold blue]Verdis[/bold blue] analyzing "
        f"[bold]{resolved}[/bold] ({len(files)} file(s))\n"
    )

    # --- Per-file analysis ---
    all_findings: list[Finding] = []
    for file_path_str, code in files:
        if _cancel_requested:
            logger.warning("analysis_cancelled_by_user")
            console.print("\n[bold yellow]Analysis cancelled by user.[/bold yellow]")
            if analysis_session_id is not None:
                await session_repo.fail_session(analysis_session_id, "Cancelled by user")
            break

        language = detect_language(file_path_str)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=True,
        ) as progress:
            progress.add_task(f"Analyzing {Path(file_path_str).name}...", total=None)
            ctx = AgentContext(
                file_path=file_path_str,
                code=code,
                language=language,
                project_path=str(resolved),
                session_id=analysis_session_id or "",
            )
            file_findings = await crew.analyze(ctx)

        all_findings.extend(file_findings)

        logger.info(
            "file_analyzed",
            file=Path(file_path_str).name,
            findings=len(file_findings),
        )
        console.print(f"  [dim]{Path(file_path_str).name}:[/dim] {len(file_findings)} findings")

    # --- Persist findings to DB ---
    if all_findings and analysis_session_id:
        finding_dicts = [{**f.to_dict(), "fingerprint": f.fingerprint()} for f in all_findings]
        saved = await findings_store.save_findings(
            project_id=project_id,
            session_id=analysis_session_id,
            findings=finding_dicts,
        )
        logger.info("findings_persisted", saved=saved, total=len(all_findings))

    # --- Complete session ---
    duration = time.monotonic() - start_time
    if analysis_session_id and not _cancel_requested:
        await session_repo.complete_session(
            analysis_session_id,
            findings_count=len(all_findings),
            duration_seconds=duration,
        )

    # --- Output ---
    if output == "terminal":
        from verdis.output.terminal import format_findings

        format_findings(all_findings, console=console)

    elif output == "json":
        from verdis.output.json_writer import write_findings_json

        out_path = output_file or Path(f"verdis-findings-{int(time.time())}.json")
        written = write_findings_json(all_findings, out_path)
        console.print(f"[green]JSON output written to:[/green] {written}")

    elif output == "markdown":
        from verdis.output.markdown_writer import write_findings_markdown

        out_path = output_file or Path(f"verdis-report-{int(time.time())}.md")
        written = write_findings_markdown(all_findings, out_path)
        console.print(f"[green]Markdown report written to:[/green] {written}")

    elif output == "sarif":
        from datetime import UTC, datetime

        from verdis.output.sarif import write_findings_sarif

        out_path = output_file or Path(f"verdis-findings-{int(time.time())}.sarif")
        written = write_findings_sarif(
            all_findings,
            out_path,
            start_time=datetime.fromtimestamp(time.time() - duration, tz=UTC),
            end_time=datetime.now(tz=UTC),
        )
        console.print(f"[green]SARIF output written to:[/green] {written}")

    else:
        console.print(f"[yellow]Unknown output format '{output}'. Using terminal.[/yellow]")
        from verdis.output.terminal import format_findings

        format_findings(all_findings, console=console)

    console.print(
        f"\n[dim]Analysis complete in {duration:.1f}s — {len(all_findings)} total findings.[/dim]"
    )

    # Flush pending OTel spans before exit
    if tracing_cleanup is not None:
        tracing_cleanup()


# ---------------------------------------------------------------------------
# serve command (dashboard)
# ---------------------------------------------------------------------------

try:
    import fastapi as _fastapi  # noqa: E402, F401
    import uvicorn as _uvicorn  # noqa: E402, F401

    del _uvicorn, _fastapi
except ImportError:
    pass  # Dashboard extras (uvicorn, fastapi) not installed
else:
    from verdis.cli.serve import serve_command  # noqa: E402

    app.command(name="serve")(serve_command)


if __name__ == "__main__":
    app()
