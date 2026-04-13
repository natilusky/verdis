# pyright: reportMissingTypeStubs=false, reportAssignmentType=false
"""OpenTelemetry tracing and log export wiring for Verdis."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.ext.asyncio import AsyncEngine


def add_open_telemetry_spans(
    _logger: Any,
    _method: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    """Structlog processor that injects OTel span/trace IDs into every log event.

    Args:
        _logger: Unused logger instance (required by structlog processor protocol).
        _method: Unused method name (required by structlog processor protocol).
        event_dict: The mutable event dictionary for the current log entry.

    Returns:
        The enriched event dictionary with trace context fields.
    """
    span = trace.get_current_span()
    ctx = span.get_span_context()

    if ctx.is_valid:
        event_dict["span_id"] = format(ctx.span_id, "016x")
        event_dict["trace_id"] = format(ctx.trace_id, "032x")

        # Parent span id is available on ReadableSpan (recorded spans).
        parent = getattr(span, "parent", None)
        if parent is not None:
            event_dict["parent_span_id"] = format(parent.span_id, "016x")

    return event_dict


def setup_tracing(
    service_name: str = "verdis",
    endpoint: str = "localhost:4317",
) -> Callable[[], None]:
    """Bootstrap OpenTelemetry tracing and log export to a local Jaeger instance.

    Args:
        service_name: The ``service.name`` resource attribute.
        endpoint: gRPC endpoint for the OTLP exporter (Jaeger collector).

    Returns:
        A cleanup callable that shuts down both the tracer and logger providers.
    """
    from verdis import __version__

    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": __version__,
        }
    )

    # --- Tracer provider ---
    tracer_provider = TracerProvider(resource=resource)
    span_exporter = OTLPSpanExporter(endpoint=endpoint, insecure=True)
    tracer_provider.add_span_processor(BatchSpanProcessor(span_exporter))
    trace.set_tracer_provider(tracer_provider)

    # --- Logger provider (OTel log bridge) ---
    log_exporter = OTLPLogExporter(endpoint=endpoint, insecure=True)
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter))

    handler = LoggingHandler(logger_provider=logger_provider)
    logging.getLogger().addHandler(handler)

    def _cleanup() -> None:
        tracer_provider.shutdown()
        logger_provider.shutdown()

    return _cleanup


def instrument_sqlalchemy(engine: AsyncEngine) -> None:
    """Attach OpenTelemetry auto-instrumentation to a SQLAlchemy async engine.

    Args:
        engine: The SQLAlchemy ``AsyncEngine`` to instrument.
    """
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)


def instrument_httpx() -> None:
    """Enable OpenTelemetry auto-instrumentation for all httpx HTTP calls."""
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

    HTTPXClientInstrumentor().instrument()
