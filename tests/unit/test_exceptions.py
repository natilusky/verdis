"""Tests for Verdis exception hierarchy."""

from __future__ import annotations

import pytest

from verdis.exceptions import (
    AnalysisError,
    CircuitBreakerOpenError,
    ConfigError,
    DbCorruptionError,
    LlmOOMError,
    LlmTimeoutError,
    ModelNotFoundError,
    NotificationError,
    OllamaUnavailableError,
    VerdisError,
)


class TestVerdisError:
    """Test base VerdisError class."""

    def test_init_with_message(self) -> None:
        """Test initialization with message."""
        exc = VerdisError("test error")
        assert str(exc) == "[E000] test error"
        assert exc.message == "test error"
        assert exc.error_code == "E000"
        assert exc.context == {}

    def test_init_with_custom_error_code(self) -> None:
        """Test initialization with custom error code."""
        exc = VerdisError("test error", error_code="CUSTOM")
        assert exc.error_code == "CUSTOM"
        assert str(exc) == "[CUSTOM] test error"

    def test_init_with_context(self) -> None:
        """Test initialization with context dict."""
        ctx = {"key": "value", "num": 42}
        exc = VerdisError("test error", context=ctx)
        assert exc.context == ctx
        assert exc.context["key"] == "value"

    def test_str_includes_error_code(self) -> None:
        """Test string representation includes error code."""
        exc = VerdisError("something failed", error_code="E999")
        assert "[E999]" in str(exc)
        assert "something failed" in str(exc)

    def test_repr_for_debugging(self) -> None:
        """Test repr includes all details."""
        exc = VerdisError(
            "test error",
            error_code="E123",
            context={"detail": "info"},
        )
        repr_str = repr(exc)
        assert "VerdisError" in repr_str
        assert "E123" in repr_str
        assert "detail" in repr_str

    def test_inheritance_as_exception(self) -> None:
        """Test that VerdisError is a proper Exception."""
        exc = VerdisError("test")
        assert isinstance(exc, Exception)
        with pytest.raises(VerdisError):
            raise exc

    def test_context_is_mutable(self) -> None:
        """Test that context dict can be modified."""
        exc = VerdisError("test", context={"a": 1})
        exc.context["b"] = 2
        assert exc.context == {"a": 1, "b": 2}


class TestAnalysisError:
    """Test AnalysisError and its subclasses."""

    def test_analysis_error_code(self) -> None:
        """Test AnalysisError has correct error code."""
        exc = AnalysisError("test")
        assert exc.error_code == "E100"
        assert isinstance(exc, VerdisError)

    def test_llm_timeout_error_code(self) -> None:
        """Test LlmTimeoutError has E101 code."""
        exc = LlmTimeoutError("timeout")
        assert exc.error_code == "E101"
        assert isinstance(exc, AnalysisError)

    def test_llm_oom_error_code(self) -> None:
        """Test LlmOOMError has E102 code."""
        exc = LlmOOMError("out of memory")
        assert exc.error_code == "E102"
        assert isinstance(exc, AnalysisError)

    def test_ollama_unavailable_error_code(self) -> None:
        """Test OllamaUnavailableError has E103 code."""
        exc = OllamaUnavailableError("ollama not running")
        assert exc.error_code == "E103"
        assert isinstance(exc, AnalysisError)

    def test_model_not_found_error_code(self) -> None:
        """Test ModelNotFoundError has E104 code."""
        exc = ModelNotFoundError("model xyz not found")
        assert exc.error_code == "E104"
        assert isinstance(exc, AnalysisError)

    def test_analysis_error_inheritance_chain(self) -> None:
        """Test inheritance chain for analysis errors."""
        exc = LlmTimeoutError("test")
        assert isinstance(exc, AnalysisError)
        assert isinstance(exc, VerdisError)
        assert isinstance(exc, Exception)


class TestOtherErrors:
    """Test other VerdisError subclasses."""

    def test_circuit_breaker_open_error_code(self) -> None:
        """Test CircuitBreakerOpenError has E200 code."""
        exc = CircuitBreakerOpenError("circuit open")
        assert exc.error_code == "E200"
        assert isinstance(exc, VerdisError)

    def test_db_corruption_error_code(self) -> None:
        """Test DbCorruptionError has E300 code."""
        exc = DbCorruptionError("db corrupt")
        assert exc.error_code == "E300"
        assert isinstance(exc, VerdisError)

    def test_config_error_code(self) -> None:
        """Test ConfigError has E400 code."""
        exc = ConfigError("bad config")
        assert exc.error_code == "E400"
        assert isinstance(exc, VerdisError)

    def test_notification_error_code(self) -> None:
        """Test NotificationError has E500 code."""
        exc = NotificationError("notification failed")
        assert exc.error_code == "E500"
        assert isinstance(exc, VerdisError)


class TestErrorContextHandling:
    """Test context dict handling across exceptions."""

    def test_context_preserved_in_subclass(self) -> None:
        """Test that context is preserved when using subclass."""
        ctx = {"model": "qwen", "timeout": 30}
        exc = LlmTimeoutError("timeout", context=ctx)
        assert exc.context == ctx

    def test_empty_context_default(self) -> None:
        """Test that context defaults to empty dict."""
        exc = OllamaUnavailableError("unavailable")
        assert exc.context == {}
        assert isinstance(exc.context, dict)

    def test_context_none_becomes_empty_dict(self) -> None:
        """Test that None context becomes empty dict."""
        exc = VerdisError("test", context=None)
        assert exc.context == {}

    def test_context_with_nested_dict(self) -> None:
        """Test context with nested structures."""
        ctx = {
            "error": {"type": "timeout", "value": 30},
            "service": "ollama",
        }
        exc = LlmTimeoutError("timeout", context=ctx)
        assert exc.context["error"]["type"] == "timeout"


class TestErrorStringRepresentation:
    """Test string representations of errors."""

    def test_str_format_includes_code_and_message(self) -> None:
        """Test str format is [CODE] message."""
        exc = VerdisError("something went wrong", error_code="E999")
        assert str(exc) == "[E999] something went wrong"

    def test_repr_includes_class_name(self) -> None:
        """Test repr includes class name."""
        exc = CircuitBreakerOpenError("open")
        assert "CircuitBreakerOpenError" in repr(exc)

    def test_repr_includes_error_code(self) -> None:
        """Test repr includes error code."""
        exc = LlmTimeoutError("timeout")
        assert "E101" in repr(exc)

    def test_repr_includes_context_when_present(self) -> None:
        """Test repr includes context when not empty."""
        exc = ConfigError("bad", context={"file": "config.toml"})
        repr_str = repr(exc)
        assert "context=" in repr_str
        assert "file" in repr_str


class TestExceptionRaising:
    """Test raising and catching exceptions."""

    def test_raise_and_catch_base(self) -> None:
        """Test raising and catching VerdisError."""
        with pytest.raises(VerdisError) as exc_info:
            raise VerdisError("test error")
        assert "test error" in str(exc_info.value)

    def test_raise_and_catch_specific_subclass(self) -> None:
        """Test catching specific subclass."""
        with pytest.raises(LlmTimeoutError):
            raise LlmTimeoutError("timeout")

    def test_catch_parent_catches_child(self) -> None:
        """Test that catching parent catches child."""
        with pytest.raises(AnalysisError):
            raise LlmOOMError("out of memory")

    def test_catch_verdis_error_catches_all(self) -> None:
        """Test that catching VerdisError catches all subclasses."""
        exceptions = [
            LlmTimeoutError("timeout"),
            CircuitBreakerOpenError("open"),
            DbCorruptionError("corrupt"),
        ]
        for exc in exceptions:
            with pytest.raises(VerdisError):
                raise exc

    def test_exception_context_preserved_after_raise(self) -> None:
        """Test context is preserved after raising."""
        ctx = {"step": "inference", "model": "qwen"}
        with pytest.raises(LlmTimeoutError) as exc_info:
            raise LlmTimeoutError("timeout", context=ctx)
        assert exc_info.value.context == ctx


class TestErrorCodeUniqueness:
    """Test that error codes are unique across hierarchy."""

    def test_all_error_codes_unique(self) -> None:
        """Test that all error codes are distinct."""
        error_classes = [
            VerdisError,
            AnalysisError,
            LlmTimeoutError,
            LlmOOMError,
            OllamaUnavailableError,
            ModelNotFoundError,
            CircuitBreakerOpenError,
            DbCorruptionError,
            ConfigError,
            NotificationError,
        ]
        codes = [cls.error_code for cls in error_classes]
        # Create instances to verify codes
        instances = [cls("test") for cls in error_classes]
        # Verify that instances have accessible error_code (implicitly tested)
        assert all(hasattr(inst, "error_code") for inst in instances)
        # Check no duplicates in main set
        assert len(set(codes)) == len(codes)

    def test_error_code_format(self) -> None:
        """Test that all error codes follow E### format."""
        error_classes = [
            VerdisError,
            AnalysisError,
            LlmTimeoutError,
            LlmOOMError,
            OllamaUnavailableError,
            ModelNotFoundError,
            CircuitBreakerOpenError,
            DbCorruptionError,
            ConfigError,
            NotificationError,
        ]
        for exc_class in error_classes:
            inst = exc_class("test")
            assert inst.error_code.startswith("E")
            assert len(inst.error_code) == 4
            assert inst.error_code[1:].isdigit()
