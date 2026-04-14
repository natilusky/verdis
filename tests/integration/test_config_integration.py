"""Integration tests for config → CLI behavior pipeline."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from verdis.cli.main import app

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


class TestConfigIntegration:
    def test_config_init_then_show(self, tmp_path: Path, monkeypatch: object) -> None:
        """Full flow: init config → show config → verify values."""
        monkeypatch.chdir(tmp_path)  # type: ignore[attr-defined]
        # Init
        result = runner.invoke(app, ["config", "init"])
        assert result.exit_code == 0
        assert (tmp_path / ".verdis.toml").exists()

        # Show
        result = runner.invoke(app, ["config", "show"])
        assert result.exit_code == 0
        assert "qwen2.5-coder:14b" in result.output

        # Validate
        result = runner.invoke(
            app, ["config", "validate", "--file", str(tmp_path / ".verdis.toml")]
        )
        assert result.exit_code == 0

    def test_env_overrides_toml_in_show(self, tmp_path: Path, monkeypatch: object) -> None:
        """Env vars override TOML values in config show."""
        monkeypatch.chdir(tmp_path)  # type: ignore[attr-defined]
        (tmp_path / ".verdis.toml").write_text('[models]\ndefault_model = "from-file"\n')
        monkeypatch.setenv("VERDIS_MODELS__DEFAULT_MODEL", "from-env")  # type: ignore[attr-defined]

        result = runner.invoke(app, ["config", "show"])
        assert result.exit_code == 0
        assert "from-env" in result.output

    def test_config_show_json_is_parseable(self, tmp_path: Path, monkeypatch: object) -> None:
        """config show --json outputs valid, parseable JSON."""
        monkeypatch.chdir(tmp_path)  # type: ignore[attr-defined]
        result = runner.invoke(app, ["config", "show", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert isinstance(data["models"]["inference_timeout"], int)

    def test_invalid_config_detected_by_validate(self, tmp_path: Path, monkeypatch: object) -> None:
        """Validate correctly rejects invalid config."""
        monkeypatch.chdir(tmp_path)  # type: ignore[attr-defined]
        (tmp_path / ".verdis.toml").write_text("[models]\ninference_timeout = 9999\n")
        result = runner.invoke(
            app, ["config", "validate", "--file", str(tmp_path / ".verdis.toml")]
        )
        assert result.exit_code == 1
