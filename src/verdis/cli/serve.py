"""The `verdis serve` CLI command — starts the dashboard server.

Launches a FastAPI server on 127.0.0.1 with a random session token,
then opens a pywebview native window pointing at it.
"""

from __future__ import annotations

import socket
import threading
from typing import Annotated

import structlog
import typer
import uvicorn

logger = structlog.get_logger(__name__)

DEFAULT_PORT = 7680


def _find_free_port(preferred: int) -> int:
    """Try the preferred port, fall back to OS-assigned if busy."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]


def serve_command(
    port: Annotated[
        int,
        typer.Option("--port", "-p", help="Port to bind (default 7680, auto-discovers if busy)."),
    ] = DEFAULT_PORT,
    no_browser: Annotated[
        bool,
        typer.Option("--no-browser", help="Don't open pywebview window (headless API mode)."),
    ] = False,
) -> None:
    """Start the Verdis dashboard server."""
    import asyncio

    from verdis.api.middleware import generate_session_token
    from verdis.api.server import create_app
    from verdis.db.engine import get_engine, get_session_factory, init_db

    actual_port = _find_free_port(port)
    session_token = generate_session_token()

    # Initialize database
    engine = get_engine()
    asyncio.run(init_db(engine))
    session_factory = get_session_factory(engine)

    app = create_app(
        session_token=session_token,
        port=actual_port,
        session_factory=session_factory,
    )

    console = typer.echo
    console(f"Verdis Dashboard starting on http://127.0.0.1:{actual_port}")
    console(f"Session token: {session_token}")

    if no_browser:
        # Headless mode — just run uvicorn
        uvicorn.run(
            app,
            host="127.0.0.1",
            port=actual_port,
            log_level="info",
        )
    else:
        # Start uvicorn in a background thread, then open pywebview
        server_config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=actual_port,
            log_level="info",
        )
        server = uvicorn.Server(server_config)

        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()

        try:
            import webview  # pywebview

            # JS bridge injects X-Session-Token on all fetch calls
            class TokenBridge:
                def get_token(self) -> str:
                    return session_token

            webview.create_window(
                "Verdis Dashboard",
                url=f"http://127.0.0.1:{actual_port}",
                js_api=TokenBridge(),
                width=1280,
                height=800,
                min_size=(800, 600),
            )
            webview.start()
        except ImportError:
            console("pywebview not installed — running in headless mode.")
            console("Install with: uv pip install pywebview")
            thread.join()
        finally:
            server.should_exit = True
