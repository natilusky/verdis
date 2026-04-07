"""Tests for VerdisConfig Pydantic Settings model."""

from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestVerdisConfigDefaults:
    """Test that VerdisConfig has sensible defaults."""

    def test_default_model(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.models.default_model == "qwen2.5-coder:14b"

    def test_default_fallback_model(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.models.fallback_model == "qwen3:4b"

    def test_default_ollama_endpoint(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert str(cfg.models.ollama_endpoint) == "http://localhost:11434/"

    def test_default_inference_timeout(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.models.inference_timeout == 300

    def test_default_log_level(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.logging.level == "info"

    def test_default_output_format(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.output.format == "terminal"

    def test_default_cache_enabled(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.cache.enabled is True

    def test_default_cache_ttl(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.cache.ttl_seconds == 3600

    def test_default_analysis_max_workers(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.analysis.max_workers == 3

    def test_default_analysis_passes(self):
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.analysis.passes == 3


class TestVerdisConfigValidation:
    """Test that invalid values are rejected."""

    def test_invalid_log_level_rejected(self):
        from verdis.config.settings import LoggingConfig, VerdisConfig

        with pytest.raises(ValidationError):
            VerdisConfig(logging=LoggingConfig(level="verbose"))

    def test_timeout_below_minimum_rejected(self):
        from verdis.config.settings import ModelsConfig, VerdisConfig

        with pytest.raises(ValidationError):
            VerdisConfig(models=ModelsConfig(inference_timeout=2))

    def test_timeout_above_maximum_rejected(self):
        from verdis.config.settings import ModelsConfig, VerdisConfig

        with pytest.raises(ValidationError):
            VerdisConfig(models=ModelsConfig(inference_timeout=600))

    def test_timeout_at_minimum_accepted(self):
        from verdis.config.settings import ModelsConfig, VerdisConfig

        cfg = VerdisConfig(models=ModelsConfig(inference_timeout=5))
        assert cfg.models.inference_timeout == 5

    def test_timeout_at_maximum_accepted(self):
        from verdis.config.settings import ModelsConfig, VerdisConfig

        cfg = VerdisConfig(models=ModelsConfig(inference_timeout=300))
        assert cfg.models.inference_timeout == 300

    def test_invalid_model_name_rejected(self):
        from verdis.config.settings import ModelsConfig, VerdisConfig

        with pytest.raises(ValidationError):
            VerdisConfig(models=ModelsConfig(default_model="model with spaces!"))

    def test_extra_keys_rejected(self):
        from verdis.config.settings import VerdisConfig

        with pytest.raises(ValidationError):
            VerdisConfig.model_validate({"nonexistent_section": {"key": "val"}})

    def test_negative_cache_ttl_rejected(self):
        from verdis.config.settings import CacheConfig, VerdisConfig

        with pytest.raises(ValidationError):
            VerdisConfig(cache=CacheConfig(ttl_seconds=-1))

    def test_max_findings_zero_rejected(self):
        from verdis.config.settings import OutputConfig, VerdisConfig

        with pytest.raises(ValidationError):
            VerdisConfig(output=OutputConfig(max_findings=0))


class TestVerdisConfigEnvOverride:
    """Test environment variable overrides with VERDIS_ prefix."""

    def test_env_overrides_model(self, monkeypatch):
        monkeypatch.setenv("VERDIS_MODELS__DEFAULT_MODEL", "gemma4:26b")
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.models.default_model == "gemma4:26b"

    def test_env_overrides_log_level(self, monkeypatch):
        monkeypatch.setenv("VERDIS_LOGGING__LEVEL", "debug")
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.logging.level == "debug"

    def test_env_overrides_timeout(self, monkeypatch):
        monkeypatch.setenv("VERDIS_MODELS__INFERENCE_TIMEOUT", "60")
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.models.inference_timeout == 60


class TestVerdisConfigTomlLoading:
    """Test loading from TOML files.

    NOTE: pydantic-settings does NOT support `_toml_file` as an instantiation
    kwarg (unlike `_env_file` which IS supported). The TOML file path is set
    via SettingsConfigDict(toml_file=...) which resolves relative to CWD.
    So tests must use monkeypatch.chdir(tmp_path) to control which .verdis.toml
    gets loaded.
    """

    def test_loads_from_project_toml(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".verdis.toml").write_text('[models]\ndefault_model = "test-model"\n')
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.models.default_model == "test-model"

    def test_env_overrides_toml(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".verdis.toml").write_text('[models]\ndefault_model = "from-toml"\n')
        monkeypatch.setenv("VERDIS_MODELS__DEFAULT_MODEL", "from-env")
        from verdis.config.settings import VerdisConfig

        cfg = VerdisConfig()
        assert cfg.models.default_model == "from-env"


class TestSecretMasking:
    """Test that sensitive fields are masked."""

    def test_slack_webhook_masked_in_repr(self):
        from verdis.config.settings import NotificationsConfig, VerdisConfig

        cfg = VerdisConfig(
            notifications=NotificationsConfig(slack_webhook="https://hooks.slack.com/secret")
        )
        assert "secret" not in repr(cfg.notifications.slack_webhook)
        assert "**" in repr(cfg.notifications.slack_webhook)
