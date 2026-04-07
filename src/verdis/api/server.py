"""FastAPI application factory for the Verdis dashboard.

Creates a FastAPI app with:
- Host header validation middleware (DNS rebinding protection)
- Session token authentication via X-Session-Token header
- CORS restricted to 127.0.0.1
- API routers mounted BEFORE StaticFiles (prevents route shadowing)
- Static file serving for the React frontend
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from verdis.api.deps import set_session_factory
from verdis.api.middleware import (
    HostValidationMiddleware,
    SessionTokenMiddleware,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = structlog.get_logger(__name__)

# Default path for built frontend assets
_FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent.parent / "frontend" / "dist"


def create_app(
    *,
    session_token: str,
    port: int = 7680,
    session_factory: async_sessionmaker[AsyncSession],
    static_dir: Path | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application.

    Args:
        session_token: Secret token for X-Session-Token authentication.
        port: Port the server will bind to (used for Host validation + CORS).
        session_factory: Async SQLAlchemy session factory for DB access.
        static_dir: Path to built frontend assets. Defaults to frontend/dist/.

    Returns:
        Configured FastAPI application.
    """
    app = FastAPI(
        title="Verdis Dashboard API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    # -- Configure shared DB dependency --
    set_session_factory(session_factory)

    # -- Security middleware (Starlette LIFO: last-added runs first) --
    # Execution order: HostValidation → CORS → SessionToken
    app.add_middleware(SessionTokenMiddleware, token=session_token)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[f"http://127.0.0.1:{port}"],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["X-Session-Token", "Content-Type"],
        allow_credentials=False,
    )

    # Added last = outermost = runs first (DNS rebinding gate)
    app.add_middleware(HostValidationMiddleware, port=port)

    # -- Mount API routers FIRST (before StaticFiles) --
    from verdis.api.routes.findings import router as findings_router
    from verdis.api.routes.health import router as health_router
    from verdis.api.routes.projects import router as projects_router
    from verdis.api.routes.sessions import router as sessions_router
    from verdis.api.routes.stream import router as stream_router

    app.include_router(health_router)
    app.include_router(projects_router)
    app.include_router(findings_router)
    app.include_router(sessions_router)
    app.include_router(stream_router)

    # -- Serve index.html with session token injected as <meta> tag --
    dist = static_dir or _FRONTEND_DIST
    if dist.is_dir():
        index_html = dist / "index.html"
        if index_html.is_file():
            _original_html = index_html.read_text(encoding="utf-8")
            _injected_html = _original_html.replace(
                "</head>",
                f'<meta name="session-token" content="{session_token}"></head>',
            )

            from starlette.responses import HTMLResponse

            @app.get("/", response_class=HTMLResponse, include_in_schema=False)
            async def serve_index() -> HTMLResponse:  # pyright: ignore[reportUnusedFunction]
                return HTMLResponse(_injected_html)

        app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
        logger.info("frontend_mounted", path=str(dist))
    else:
        logger.warning("frontend_not_found", path=str(dist))

    return app
