"""Comprehensive error hierarchy for Verdis with structured context."""

from __future__ import annotations

__all__ = [
    "AnalysisError",
    "CircuitBreakerOpenError",
    "ConfigError",
    "DbCorruptionError",
    "LlmOOMError",
    "LlmTimeoutError",
    "ModelNotFoundError",
    "NotificationError",
    "OllamaUnavailableError",
    "VerdisError",
]


class VerdisError(Exception):
    """Base exception for all Verdis errors with error_code and context.

    Attributes:
        error_code: Unique error identifier (e.g., "E000").
        context: Structured metadata dict for debugging.
    """

    error_code: str = "E000"

    def __init__(
        self,
        message: str,
        *,
        error_code: str | None = None,
        context: dict[str, object] | None = None,
    ) -> None:
        """Initialize VerdisError with optional context.

        Args:
            message: Human-readable error message.
            error_code: Optional override of class error_code.
            context: Optional dict with structured metadata.
        """
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code
        self.context = context or {}

    def __str__(self) -> str:
        """Return string representation with error code."""
        return f"[{self.error_code}] {self.message}"

    def __repr__(self) -> str:
        """Return detailed representation for debugging."""
        context_str = f", context={self.context}" if self.context else ""
        return (
            f"{self.__class__.__name__}({self.message!r}, "
            f"error_code={self.error_code!r}{context_str})"
        )


class AnalysisError(VerdisError):
    """Base exception for analysis-related errors."""

    error_code: str = "E100"


class LlmTimeoutError(AnalysisError):
    """LLM request exceeded timeout."""

    error_code: str = "E101"


class LlmOOMError(AnalysisError):
    """LLM ran out of memory during inference."""

    error_code: str = "E102"


class OllamaUnavailableError(AnalysisError):
    """Ollama service is not available."""

    error_code: str = "E103"


class ModelNotFoundError(AnalysisError):
    """Requested LLM model not found in Ollama."""

    error_code: str = "E104"


class CircuitBreakerOpenError(VerdisError):
    """Circuit breaker is in Open state; request rejected."""

    error_code: str = "E200"


class DbCorruptionError(VerdisError):
    """Database corruption detected."""

    error_code: str = "E300"


class ConfigError(VerdisError):
    """Configuration error."""

    error_code: str = "E400"


class NotificationError(VerdisError):
    """Notification delivery failed."""

    error_code: str = "E500"
