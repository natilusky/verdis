# pyright: reportReturnType=false, reportArgumentType=false, reportOptionalMemberAccess=false, reportAttributeAccessIssue=false, reportGeneralTypeIssues=false, reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false, reportUnknownArgumentType=false
"""Fallback chain for model degradation and LLM redundancy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

import structlog

from verdis.exceptions import (
    CircuitBreakerOpenError,
    LlmOOMError,
    LlmTimeoutError,
    OllamaUnavailableError,
    VerdisError,
)

__all__ = ["FallbackChain", "ModelConfig"]

logger = structlog.get_logger(__name__)


@dataclass
class ModelConfig:
    """Configuration for a single model in the fallback chain.

    Attributes:
        name: Model identifier (e.g., "qwen2.5-coder:14b").
        provider: Provider name ("ollama" or "litellm").
        max_context_tokens: Maximum context window size.
        timeout: Request timeout in seconds.
        priority: Lower values = higher priority (0 = first).
    """

    name: str
    provider: str
    max_context_tokens: int = 16384
    timeout: float = 300.0
    priority: int = 0

    def __post_init__(self) -> None:
        """Validate model config."""
        if self.provider not in ("ollama", "litellm"):
            msg = f"Invalid provider: {self.provider}"
            raise ValueError(msg)
        if self.timeout <= 0:
            msg = "timeout must be positive"
            raise ValueError(msg)
        if self.max_context_tokens <= 0:
            msg = "max_context_tokens must be positive"
            raise ValueError(msg)


class FallbackChain:
    """Ordered fallback chain of model configurations.

    Tries models in priority order. On failure, advances to the next.
    Tracks which model succeeded for transparency.

    Attributes:
        models: List of ModelConfig in priority order.
    """

    def __init__(self, models: list[ModelConfig] | None = None) -> None:
        """Initialize the fallback chain.

        Args:
            models: List of ModelConfig in priority order. If None, uses
                default chain (qwen2.5-coder:14b → qwen3:4b).
        """
        self.models = models or self._get_default_chain()
        # Sort by priority (lower = first)
        self.models.sort(key=lambda m: m.priority)

    @staticmethod
    def _get_default_chain() -> list[ModelConfig]:
        """Return the default model fallback chain.

        Default chain:
        1. default_model from config (primary, large context)
        2. fallback_model from config (fallback, smaller)

        Returns:
            List of ModelConfig in default priority order.
        """
        primary_name = "qwen2.5-coder:14b"
        fallback_name = "qwen3:4b"
        primary_timeout = 300.0
        fallback_timeout = 120.0
        try:
            from verdis.config import get_config

            cfg = get_config()
            primary_name = cfg.models.default_model
            fallback_name = cfg.models.fallback_model
            primary_timeout = float(cfg.models.inference_timeout)
            fallback_timeout = min(120.0, primary_timeout)
        except Exception:
            logger.debug("config_load_failed_using_defaults", exc_info=True)
        return [
            ModelConfig(
                name=primary_name,
                provider="ollama",
                max_context_tokens=32768,
                timeout=primary_timeout,
                priority=0,
            ),
            ModelConfig(
                name=fallback_name,
                provider="ollama",
                max_context_tokens=8192,
                timeout=fallback_timeout,
                priority=1,
            ),
        ]

    async def execute[T](
        self, func: Callable[..., T], *args: Any, **kwargs: Any
    ) -> tuple[T, ModelConfig]:
        """Try func with each model until one succeeds.

        Attempts to execute func(model_name, *args, **kwargs) for each
        model in priority order, passing model_name as the first
        positional argument. Handles various failure modes:
        - LlmOOMError: log and try smaller model
        - LlmTimeoutError: log and try next model
        - OllamaUnavailableError: skip all ollama models, try litellm
        - CircuitBreakerOpenError: skip this model
        - Other errors: propagate immediately

        Args:
            func: Async callable whose first positional arg is model_name.
            *args: Additional positional arguments to pass to func.
            **kwargs: Keyword arguments to pass to func.

        Returns:
            Tuple of (result, ModelConfig that succeeded).

        Raises:
            VerdisError: If all models exhausted.
        """
        attempted_models = []
        last_error: Exception | None = None
        skip_ollama = False

        for model_config in self.models:
            # Skip ollama models if service is unavailable
            if skip_ollama and model_config.provider == "ollama":
                logger.debug(
                    "fallback_skipping_ollama_model",
                    model=model_config.name,
                )
                continue

            attempted_models.append(model_config.name)

            try:
                logger.info(
                    "fallback_attempting_model",
                    model=model_config.name,
                    attempt=len(attempted_models),
                )

                # Execute with this model
                result = await func(model_config.name, *args, **kwargs)

                logger.info(
                    "fallback_model_succeeded",
                    model=model_config.name,
                    attempts=len(attempted_models),
                )
                return (result, model_config)

            except LlmTimeoutError as e:
                logger.warning(
                    "fallback_model_timeout",
                    model=model_config.name,
                    error=str(e),
                )
                last_error = e
                # Continue to next model

            except LlmOOMError as e:
                logger.warning(
                    "fallback_model_oom",
                    model=model_config.name,
                    error=str(e),
                )
                last_error = e
                # Continue to next model

            except OllamaUnavailableError as e:
                logger.warning(
                    "fallback_ollama_unavailable",
                    error=str(e),
                )
                skip_ollama = True
                last_error = e
                # Continue, potentially trying litellm models

            except CircuitBreakerOpenError as e:
                logger.warning(
                    "fallback_circuit_breaker_open",
                    model=model_config.name,
                    error=str(e),
                )
                last_error = e
                # Continue to next model

            except Exception as e:
                # Unexpected error - propagate
                logger.error(
                    "fallback_unexpected_error",
                    model=model_config.name,
                    error=str(e),
                    error_type=type(e).__name__,
                )
                raise

        # All models exhausted
        error_msg = (
            f"All {len(self.models)} models exhausted in fallback chain. "
            f"Attempted: {attempted_models}"
        )
        logger.error(
            "fallback_chain_exhausted",
            attempted_models=attempted_models,
            model_count=len(self.models),
            last_error=str(last_error),
        )
        raise VerdisError(
            error_msg,
            error_code="E210",
            context={
                "attempted_models": attempted_models,
                "last_error": str(last_error),
            },
        ) from last_error

    def __repr__(self) -> str:
        """Return detailed representation for debugging."""
        model_names = [m.name for m in self.models]
        return f"FallbackChain(models={model_names})"
