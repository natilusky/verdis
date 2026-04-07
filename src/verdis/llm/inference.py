# pyright: reportReturnType=false, reportArgumentType=false, reportOptionalMemberAccess=false, reportAttributeAccessIssue=false, reportGeneralTypeIssues=false, reportUnknownParameterType=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeArgument=false
"""Inference engine abstraction over OllamaClient.

Provides a high-level interface for code analysis,
handling model selection, prompt construction, and response parsing.
Integrates circuit breaker and fallback chain for resilience.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

from verdis.exceptions import (
    LlmOOMError,
    LlmTimeoutError,
    OllamaUnavailableError,
)
from verdis.llm.ollama_client import (
    GenerateResponse,
    OllamaClient,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
)
from verdis.resilience.circuit_breaker import CircuitBreaker

if TYPE_CHECKING:
    from verdis.resilience.fallback import FallbackChain
    from verdis.resilience.memory import MemoryMonitor

logger = structlog.get_logger(__name__)


class InferenceEngine:
    """High-level LLM inference for code analysis.

    Wraps OllamaClient with model management, prompt loading,
    structured logging, circuit breaker protection, and
    optional fallback chain for resilient operation.
    """

    def __init__(
        self,
        client: OllamaClient,
        default_model: str | None = None,
        fallback_model: str | None = None,
        fallback_chain: FallbackChain | None = None,
        memory_monitor: MemoryMonitor | None = None,
    ) -> None:
        if default_model is None or fallback_model is None:
            try:
                from verdis.config import get_config

                cfg = get_config()
                if default_model is None:
                    default_model = cfg.models.default_model
                if fallback_model is None:
                    fallback_model = cfg.models.fallback_model
            except Exception:
                if default_model is None:
                    default_model = "qwen2.5-coder:14b"
                if fallback_model is None:
                    fallback_model = "qwen3:4b"
        self.client = client
        self.default_model = default_model
        self.fallback_model = fallback_model
        self.fallback_chain = fallback_chain
        self.memory_monitor = memory_monitor

        # Per-model circuit breakers, capped to prevent unbounded growth
        self._circuit_breakers: dict[str, CircuitBreaker] = {}
        self._max_circuit_breakers = 32

    def _get_circuit_breaker(self, model: str) -> CircuitBreaker:
        """Get or create a circuit breaker for a given model.

        Each model gets its own circuit breaker so that failures
        on one model don't block attempts on another. The cache
        is capped at _max_circuit_breakers to prevent memory growth.

        Args:
            model: Model name.

        Returns:
            CircuitBreaker instance for this model.
        """
        if model not in self._circuit_breakers:
            # Evict oldest entry if at capacity
            if len(self._circuit_breakers) >= self._max_circuit_breakers:
                oldest_key = next(iter(self._circuit_breakers))
                del self._circuit_breakers[oldest_key]
            self._circuit_breakers[model] = CircuitBreaker(
                name=f"llm-{model}",
                failure_threshold=3,
                recovery_timeout=30.0,
            )
        return self._circuit_breakers[model]

    async def _check_model_available(self, model: str) -> bool:
        """Check if a model is available in Ollama.

        Args:
            model: Model name to check.

        Returns:
            True if the model exists locally.
        """
        return await self.client.model_exists(model)

    async def is_ready(self) -> bool:
        """Check if Ollama is healthy and at least one model is available.

        Returns:
            True if Ollama is running and a usable model exists.
        """
        healthy = await self.client.health_check()
        if not healthy:
            logger.warning("ollama_not_running")
            return False

        # Check primary model, then fallback
        if await self._check_model_available(self.default_model):
            return True
        if await self._check_model_available(self.fallback_model):
            logger.info(
                "using_fallback_model",
                primary=self.default_model,
                fallback=self.fallback_model,
            )
            return True

        logger.warning(
            "no_models_available",
            primary=self.default_model,
            fallback=self.fallback_model,
        )
        return False

    async def get_available_model(self) -> str:
        """Determine which model to use based on availability.

        Considers memory constraints when a MemoryMonitor is configured,
        preferring the smaller fallback model when memory is low.

        Returns:
            The name of the best available model.

        Raises:
            OllamaModelNotFoundError: If no suitable model is found.
        """
        # Preemptive memory check: use smaller model if memory is low
        if self.memory_monitor is not None and self.memory_monitor.should_use_smaller_model():
            stats = self.memory_monitor.check_memory()
            logger.warning(
                "memory_low_preemptive_fallback",
                available_mb=stats.available_mb,
                threshold_mb=self.memory_monitor.min_available_mb,
            )
            if await self._check_model_available(self.fallback_model):
                return self.fallback_model

        if await self._check_model_available(self.default_model):
            return self.default_model
        if await self._check_model_available(self.fallback_model):
            logger.info("falling_back_to_model", model=self.fallback_model)
            return self.fallback_model
        raise OllamaModelNotFoundError(self.default_model)

    async def _generate_with_circuit_breaker(
        self,
        model: str,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.3,
        timeout: float | None = None,
    ) -> GenerateResponse:
        """Generate with circuit breaker protection.

        Wraps the OllamaClient.generate call with a per-model
        circuit breaker. Translates low-level Ollama exceptions
        into the Verdis exception hierarchy.

        Args:
            model: Model name to use.
            prompt: The analysis prompt.
            system: Optional system prompt.
            temperature: Sampling temperature.
            timeout: Request timeout override.

        Returns:
            GenerateResponse from the model.

        Raises:
            LlmTimeoutError: On timeout.
            OllamaUnavailableError: When Ollama is unreachable.
            CircuitBreakerOpenError: When circuit is open.
        """
        cb = self._get_circuit_breaker(model)

        async def _do_generate() -> GenerateResponse:
            try:
                return await self.client.generate(
                    model=model,
                    prompt=prompt,
                    system=system,
                    temperature=temperature,
                    timeout=timeout,
                )
            except OllamaTimeoutError as e:
                raise LlmTimeoutError(
                    str(e),
                    context={"model": model, "timeout": timeout},
                ) from e
            except OllamaConnectionError as e:
                raise OllamaUnavailableError(
                    str(e),
                    context={"base_url": self.client.base_url},
                ) from e
            except MemoryError as e:
                raise LlmOOMError(
                    str(e),
                    context={"model": model},
                ) from e

        return await cb.call(_do_generate)

    async def analyze(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        temperature: float = 0.3,
        timeout: float | None = None,
    ) -> GenerateResponse:
        """Send an analysis prompt to the LLM.

        When a fallback chain is configured, delegates to it for
        automatic model failover. Otherwise uses direct generation
        with circuit breaker protection.

        Args:
            prompt: The analysis prompt.
            system: Optional system prompt override.
            model: Model to use (None = auto-detect best available).
                Ignored when fallback_chain is configured.
            temperature: Sampling temperature.
            timeout: Request timeout override (does not mutate client state).

        Returns:
            GenerateResponse with the model's analysis.
        """
        if self.fallback_chain is not None and model is None:
            # Use fallback chain for resilient model selection
            # Capture prompt via closure (no default-arg binding needed)
            analysis_prompt = prompt

            async def _analyze_with_model(
                model_name: str,
                **_kwargs: Any,
            ) -> GenerateResponse:
                return await self._generate_with_circuit_breaker(
                    model_name,
                    analysis_prompt,
                    system=system,
                    temperature=temperature,
                    timeout=timeout,
                )

            logger.info(
                "analysis_start_with_fallback",
                prompt_length=len(prompt),
            )
            result, used_model = await self.fallback_chain.execute(
                _analyze_with_model, prompt=prompt
            )
            logger.info(
                "analysis_complete",
                model=used_model.name,
                prompt_length=len(prompt),
            )
            return result

        # Direct path: single model with circuit breaker
        use_model = model or await self.get_available_model()

        logger.info(
            "analysis_start",
            model=use_model,
            prompt_length=len(prompt),
        )

        return await self._generate_with_circuit_breaker(
            use_model,
            prompt,
            system=system,
            temperature=temperature,
            timeout=timeout,
        )

    @staticmethod
    def load_prompt(prompt_path: str | Path) -> str:
        """Load a prompt template from file.

        Args:
            prompt_path: Path to the .md prompt file.

        Returns:
            The prompt template string.
        """
        path = Path(prompt_path)
        if not path.exists():
            msg = f"Prompt file not found: {path}"
            raise FileNotFoundError(msg)
        return path.read_text(encoding="utf-8")

    def build_analysis_prompt(
        self,
        code: str,
        file_path: str,
        language: str,
        template: str,
        context: str = "",
    ) -> str:
        """Build a complete analysis prompt from template and code.

        Args:
            code: Source code to analyze.
            file_path: Path of the source file.
            language: Programming language.
            template: Prompt template with {placeholders}.
            context: Additional project context.

        Returns:
            The formatted prompt ready for LLM.
        """
        return template.format(
            file_path=file_path,
            language=language,
            code_snippet=code,
            project_context=context or "No additional context.",
        )
