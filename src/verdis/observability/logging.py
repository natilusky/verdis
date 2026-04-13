# pyright: reportMissingTypeStubs=false, reportAssignmentType=false
"""Structlog configuration with OpenTelemetry integration and log rotation."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import structlog
from concurrent_log_handler import ConcurrentRotatingFileHandler

from verdis.observability.tracing import add_open_telemetry_spans

_LOG_DIR = Path.home() / ".verdis" / "logs"
_LOG_FILE = _LOG_DIR / "verdis.log"
_MAX_BYTES = 10 * 1024 * 1024  # 10 MB
_BACKUP_COUNT = 5


def configure_structlog(daemon_mode: bool = False) -> None:
    """Set up structlog with OTel trace context and optional log rotation.

    Args:
        daemon_mode: When ``True`` use JSON renderer and attach a rotating
            file handler to the stdlib root logger.  When ``False`` use a
            coloured console renderer for interactive use.
    """
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        add_open_telemetry_spans,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.add_logger_name,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if daemon_mode:
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Stdlib formatter driven by structlog processors.
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    root_logger = logging.getLogger()
    # Remove any existing handlers to avoid duplicate output.
    root_logger.handlers.clear()

    if daemon_mode:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = ConcurrentRotatingFileHandler(
            str(_LOG_FILE),
            maxBytes=_MAX_BYTES,
            backupCount=_BACKUP_COUNT,
        )
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    else:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        root_logger.addHandler(stream_handler)

    root_logger.setLevel(logging.INFO)
