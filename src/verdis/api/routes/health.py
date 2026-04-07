"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from verdis import __version__

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Server health check — no auth required."""
    return {"status": "ok", "version": __version__}
