# pyright: reportMissingParameterType=false
"""Security middleware for the Verdis dashboard API.

Implements localhost hardening:
- Host header validation (DNS rebinding protection)
- Session token authentication via X-Session-Token header
"""

from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from starlette.requests import Request
    from starlette.responses import Response
    from starlette.types import ASGIApp

logger = structlog.get_logger(__name__)

# Allowed Host header values for localhost binding
_ALLOWED_HOSTS = frozenset(
    {
        "127.0.0.1",
        "localhost",
    }
)


def _is_allowed_host(host: str, port: int) -> bool:
    """Check if the Host header is a valid localhost value."""
    # Strip port suffix if present
    hostname = host.split(":")[0]
    return hostname in _ALLOWED_HOSTS


def generate_session_token() -> str:
    """Generate a cryptographically secure session token."""
    return secrets.token_urlsafe(32)


class HostValidationMiddleware(BaseHTTPMiddleware):
    """Block requests with unexpected Host headers (DNS rebinding protection)."""

    def __init__(self, app: ASGIApp, *, port: int) -> None:
        super().__init__(app)
        self._port = port

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        host = request.headers.get("host", "")
        if not _is_allowed_host(host, self._port):
            logger.warning("blocked_dns_rebinding", host=host)
            return JSONResponse(
                {"detail": "Invalid host header"},
                status_code=403,
            )
        return await call_next(request)


class SessionTokenMiddleware(BaseHTTPMiddleware):
    """Authenticate requests via X-Session-Token header.

    Skips authentication for the health endpoint so monitoring can probe it.
    """

    # Paths that do not require authentication
    _PUBLIC_PATHS = frozenset({"/api/health"})

    # SSE endpoints where EventSource can't send custom headers —
    # accept token via query parameter as fallback.
    _SSE_PATHS = frozenset({"/api/stream/findings"})

    def __init__(self, app: ASGIApp, *, token: str) -> None:
        super().__init__(app)
        self._token = token

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Only protect /api/ paths — static frontend assets are public
        if not request.url.path.startswith("/api/") or request.url.path in self._PUBLIC_PATHS:
            return await call_next(request)

        # Try header first, then query param for SSE endpoints
        provided = request.headers.get("x-session-token", "")
        if not provided and request.url.path in self._SSE_PATHS:
            provided = request.query_params.get("token", "")
        if not secrets.compare_digest(provided, self._token):
            logger.warning("invalid_session_token", path=request.url.path)
            return JSONResponse(
                {"detail": "Invalid or missing session token"},
                status_code=401,
            )
        return await call_next(request)
