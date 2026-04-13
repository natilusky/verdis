"""Observability module — OpenTelemetry tracing and structured logging."""

from __future__ import annotations

from verdis.observability.logging import configure_structlog
from verdis.observability.tracing import (
    add_open_telemetry_spans,
    instrument_httpx,
    instrument_sqlalchemy,
    setup_tracing,
)

__all__ = [
    "add_open_telemetry_spans",
    "configure_structlog",
    "instrument_httpx",
    "instrument_sqlalchemy",
    "setup_tracing",
]
