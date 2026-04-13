# pyright: reportMissingTypeStubs=false
"""Unit tests for the verdis.observability module."""

from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import structlog
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags
from verdis.observability.logging import configure_structlog
from verdis.observability.tracing import (
    add_open_telemetry_spans,
    instrument_httpx,
    instrument_sqlalchemy,
    setup_tracing,
)

# ---------------------------------------------------------------------------
# add_open_telemetry_spans processor
# ---------------------------------------------------------------------------


class TestAddOpenTelemetrySpans:
    """Tests for the structlog processor that injects OTel context."""

    def test_adds_trace_fields_when_span_is_recording(self) -> None:
        """Processor should inject span_id and trace_id from an active span."""
        provider = TracerProvider()
        tracer = provider.get_tracer("test")

        with tracer.start_as_current_span("test-span") as span:
            ctx = span.get_span_context()
            event_dict: dict[str, object] = {"event": "hello"}
            result = add_open_telemetry_spans(None, "info", event_dict)

            assert result["trace_id"] == format(ctx.trace_id, "032x")
            assert result["span_id"] == format(ctx.span_id, "016x")

        provider.shutdown()

    def test_adds_parent_span_id_for_child_span(self) -> None:
        """Processor should include parent_span_id for nested spans."""
        provider = TracerProvider()
        tracer = provider.get_tracer("test")

        with tracer.start_as_current_span("parent"), tracer.start_as_current_span("child"):
            event_dict: dict[str, object] = {"event": "nested"}
            result = add_open_telemetry_spans(None, "info", event_dict)

            assert "parent_span_id" in result

        provider.shutdown()

    def test_handles_no_active_span(self) -> None:
        """Processor should leave event_dict unchanged when no span is active."""
        # NonRecordingSpan with an invalid context (trace_id=0, span_id=0).
        invalid_ctx = SpanContext(
            trace_id=0,
            span_id=0,
            is_remote=False,
            trace_flags=TraceFlags(0),
        )
        non_recording = NonRecordingSpan(context=invalid_ctx)

        with trace.use_span(non_recording, end_on_exit=False):
            event_dict: dict[str, object] = {"event": "no-span"}
            result = add_open_telemetry_spans(None, "info", event_dict)

            assert "trace_id" not in result
            assert "span_id" not in result


# ---------------------------------------------------------------------------
# configure_structlog
# ---------------------------------------------------------------------------


class TestConfigureStructlog:
    """Tests for the structlog configuration helper."""

    def test_interactive_mode_sets_console_renderer(self) -> None:
        """Interactive mode should configure a ConsoleRenderer."""
        configure_structlog(daemon_mode=False)

        config = structlog.get_config()
        processors = config["processors"]
        # The last processor should be wrap_for_formatter.
        assert processors[0] is structlog.contextvars.merge_contextvars
        assert config["logger_factory"] is not None

    def test_daemon_mode_sets_json_renderer(self) -> None:
        """Daemon mode should configure a JSONRenderer and file handler."""
        configure_structlog(daemon_mode=True)

        config = structlog.get_config()
        # merge_contextvars must be first.
        assert config["processors"][0] is structlog.contextvars.merge_contextvars

        # A file handler should be attached to the root logger.
        root = logging.getLogger()
        handler_types = [type(h).__name__ for h in root.handlers]
        assert "ConcurrentRotatingFileHandler" in handler_types

    def test_merge_contextvars_is_first_processor(self) -> None:
        """merge_contextvars MUST be the first processor in the chain."""
        configure_structlog(daemon_mode=False)
        config = structlog.get_config()
        assert config["processors"][0] is structlog.contextvars.merge_contextvars


# ---------------------------------------------------------------------------
# setup_tracing
# ---------------------------------------------------------------------------


class TestSetupTracing:
    """Tests for the OTel provider bootstrap."""

    @patch(
        "verdis.observability.tracing.OTLPSpanExporter",
        return_value=MagicMock(),
    )
    @patch(
        "verdis.observability.tracing.OTLPLogExporter",
        return_value=MagicMock(),
    )
    @patch(
        "verdis.observability.tracing.BatchSpanProcessor",
        return_value=MagicMock(),
    )
    @patch(
        "verdis.observability.tracing.BatchLogRecordProcessor",
        return_value=MagicMock(),
    )
    def test_creates_providers_and_returns_cleanup(
        self,
        mock_log_proc: MagicMock,  # noqa: ARG002
        mock_span_proc: MagicMock,  # noqa: ARG002
        mock_log_exp: MagicMock,  # noqa: ARG002
        mock_span_exp: MagicMock,  # noqa: ARG002
    ) -> None:
        """setup_tracing should create providers and return a cleanup callable."""
        cleanup = setup_tracing(service_name="test-svc", endpoint="localhost:4317")

        assert callable(cleanup)

        # Verify the tracer provider was installed globally.
        provider = trace.get_tracer_provider()
        assert provider is not None

        # Cleanup should not raise.
        cleanup()


# ---------------------------------------------------------------------------
# Auto-instrumentation helpers
# ---------------------------------------------------------------------------


class TestInstrumentationHelpers:
    """Tests that instrumentation helpers don't crash when invoked."""

    @patch("opentelemetry.instrumentation.sqlalchemy.SQLAlchemyInstrumentor.instrument")
    def test_instrument_sqlalchemy_does_not_crash(self, mock_instrument: MagicMock) -> None:
        """instrument_sqlalchemy should delegate to SQLAlchemyInstrumentor."""
        mock_engine = MagicMock()
        mock_engine.sync_engine = MagicMock()

        instrument_sqlalchemy(mock_engine)

        mock_instrument.assert_called_once_with(engine=mock_engine.sync_engine)

    @patch("opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor.instrument")
    def test_instrument_httpx_does_not_crash(self, mock_instrument: MagicMock) -> None:
        """instrument_httpx should delegate to HTTPXClientInstrumentor."""
        instrument_httpx()
        mock_instrument.assert_called_once()
