"""Property-based tests for VerdisConfig."""

from __future__ import annotations

import tomllib

import pytest
import tomlkit
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from verdis.config.settings import CacheConfig, LoggingConfig, ModelsConfig, VerdisConfig

# -- Strategies --
valid_model_names = st.from_regex(r"[a-z][a-z0-9\.\-:]{1,30}", fullmatch=True)
valid_log_levels = st.sampled_from(["debug", "info", "warning", "error"])
valid_timeouts = st.integers(min_value=5, max_value=300)
invalid_timeouts = st.one_of(
    st.integers(max_value=4),
    st.integers(min_value=301, max_value=10000),
)


class TestConfigRoundtrip:
    @given(
        model=valid_model_names,
        level=valid_log_levels,
        timeout=valid_timeouts,
    )
    @settings(max_examples=20, deadline=None)
    def test_valid_config_roundtrips_through_toml(self, model, level, timeout):
        """A valid config serialized to TOML and deserialized back is equivalent."""
        cfg = VerdisConfig(
            models=ModelsConfig(default_model=model, inference_timeout=timeout),
            logging=LoggingConfig(level=level),
        )
        toml_str = tomlkit.dumps(cfg.model_dump(mode="json", exclude_none=True))
        data = tomllib.loads(toml_str)
        cfg2 = VerdisConfig.model_validate(data)
        assert cfg2.models.default_model == cfg.models.default_model
        assert cfg2.models.inference_timeout == cfg.models.inference_timeout
        assert cfg2.logging.level == cfg.logging.level


class TestConfigValidationBoundaries:
    @given(timeout=invalid_timeouts)
    @settings(max_examples=30, deadline=None)
    def test_invalid_timeout_always_rejected(self, timeout):
        """Timeouts outside 5-300 must always raise ValidationError."""
        with pytest.raises(ValidationError):
            VerdisConfig(models=ModelsConfig(inference_timeout=timeout))

    @given(timeout=valid_timeouts)
    @settings(max_examples=30, deadline=None)
    def test_valid_timeout_always_accepted(self, timeout):
        """Timeouts within 5-300 must always succeed."""
        cfg = VerdisConfig(models=ModelsConfig(inference_timeout=timeout))
        assert cfg.models.inference_timeout == timeout

    @given(ttl=st.integers(min_value=0, max_value=1_000_000))
    @settings(max_examples=30, deadline=None)
    def test_non_negative_cache_ttl_accepted(self, ttl):
        """Any non-negative TTL should be accepted."""
        cfg = VerdisConfig(cache=CacheConfig(ttl_seconds=ttl))
        assert cfg.cache.ttl_seconds == ttl


class TestConfigInvalidInputNeverCrashes:
    @given(content=st.text(max_size=200))
    @settings(max_examples=30)
    def test_arbitrary_text_as_toml_never_crashes(self, content):
        """Arbitrary text fed as TOML should raise a clean error, never crash."""
        try:
            tomllib.loads(content)
        except tomllib.TOMLDecodeError:
            pass
        except ValueError:
            pass
