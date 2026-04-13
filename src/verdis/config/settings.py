"""Pydantic Settings v2 configuration for Verdis."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)


class ModelsConfig(BaseModel):
    """LLM model configuration."""

    model_config = {"extra": "forbid"}

    ollama_endpoint: HttpUrl = HttpUrl("http://localhost:11434")
    default_model: str = Field(
        default="qwen2.5-coder:14b",
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:\-]{0,63}$",
    )
    fallback_model: str = Field(
        default="qwen3:4b",
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:\-]{0,63}$",
    )
    inference_timeout: int = Field(default=300, ge=5, le=300)


class AnalysisConfig(BaseModel):
    """Analysis pipeline configuration."""

    model_config = {"extra": "forbid"}

    max_workers: int = Field(default=3, ge=1, le=16)
    batch_size: int = Field(default=10, ge=1, le=100)
    hallucination_check_enabled: bool = True
    passes: int = Field(default=3, ge=1, le=10)
    min_confidence: float = Field(default=0.25, ge=0.0, le=1.0)


class OutputConfig(BaseModel):
    """Output formatting configuration."""

    model_config = {"extra": "forbid"}

    format: Literal["terminal", "json", "markdown", "sarif"] = "terminal"
    include_context: bool = True
    max_findings: int = Field(default=500, ge=1, le=10000)


class NotificationsConfig(BaseModel):
    """Notification configuration (macOS native only)."""

    model_config = {"extra": "forbid"}

    enabled: bool = True


class LoggingConfig(BaseModel):
    """Logging configuration."""

    model_config = {"extra": "forbid"}

    level: Literal["debug", "info", "warning", "error"] = "info"
    output_dir: Path = Path("~/.verdis/logs")
    retention_days: int = Field(default=30, ge=1, le=365)

    @field_validator("output_dir", mode="before")
    @classmethod
    def expand_path(cls, v: str | Path) -> Path:
        """Expand ~ in log output directory path."""
        return Path(v).expanduser()


class CacheConfig(BaseModel):
    """Cache configuration."""

    model_config = {"extra": "forbid"}

    enabled: bool = True
    ttl_seconds: int = Field(default=3600, ge=0)
    max_size_mb: int = Field(default=500, ge=1, le=10000)


class SchedulerConfig(BaseModel):
    """Scheduler idle-detection configuration."""

    model_config = {"extra": "forbid"}

    idle_timeout_seconds: float = Field(default=300.0, ge=30, le=86400)
    cpu_threshold_percent: float = Field(default=10.0, ge=1, le=100)
    poll_interval_seconds: float = Field(default=30.0, ge=5, le=600)


class VerdisConfig(BaseSettings):
    """Root Verdis configuration model.

    Loads from (in ascending priority order):
    1. ~/.verdis/config.toml  (user-level config)
    2. .verdis.toml           (project-level config, CWD)
    3. Environment variables  (VERDIS_SECTION__KEY=value)
    4. Programmatic init_settings (keyword args)
    """

    model_config = SettingsConfigDict(
        env_prefix="VERDIS_",
        env_nested_delimiter="__",
        extra="forbid",
    )

    models: ModelsConfig = ModelsConfig()
    analysis: AnalysisConfig = AnalysisConfig()
    output: OutputConfig = OutputConfig()
    notifications: NotificationsConfig = NotificationsConfig()
    scheduler: SchedulerConfig = SchedulerConfig()
    logging: LoggingConfig = LoggingConfig()
    cache: CacheConfig = CacheConfig()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Customise source priority: init > env > dotenv > toml > file_secret."""
        user_config = Path.home() / ".verdis" / "config.toml"
        toml_files = [str(user_config), ".verdis.toml"]
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            TomlConfigSettingsSource(
                settings_cls,
                toml_file=toml_files,
                deep_merge=True,
            ),
            file_secret_settings,
        )


_config: VerdisConfig | None = None


def get_config() -> VerdisConfig:
    """Return the cached global VerdisConfig, constructing it on first call."""
    global _config
    if _config is None:
        _config = VerdisConfig()
    return _config


def reset_config() -> None:
    """Reset the cached global config (useful in tests)."""
    global _config
    _config = None
