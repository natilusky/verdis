"""Tests for verdis config CLI commands."""

from __future__ import annotations

from typer.testing import CliRunner

from verdis.cli.main import app

runner = CliRunner()


class TestConfigShow:
    def test_show_returns_zero(self):
        result = runner.invoke(app, ["config", "show"])
        assert result.exit_code == 0

    def test_show_contains_models_section(self):
        result = runner.invoke(app, ["config", "show"])
        assert "models" in result.output.lower()

    def test_show_contains_default_model(self):
        result = runner.invoke(app, ["config", "show"])
        assert "qwen2.5-coder:14b" in result.output

    def test_show_json_format(self):
        import json

        result = runner.invoke(app, ["config", "show", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "models" in data

    def test_show_toml_format(self):
        result = runner.invoke(app, ["config", "show", "--toml"])
        assert result.exit_code == 0
        assert "[models]" in result.output


class TestConfigInit:
    def test_init_creates_file(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        result = runner.invoke(app, ["config", "init"])
        assert result.exit_code == 0
        assert (tmp_path / ".verdis.toml").exists()

    def test_init_refuses_overwrite(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".verdis.toml").write_text("[models]\n")
        result = runner.invoke(app, ["config", "init"])
        assert result.exit_code == 1 or "--force" in result.output

    def test_init_force_overwrites(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".verdis.toml").write_text("[models]\n")
        result = runner.invoke(app, ["config", "init", "--force"])
        assert result.exit_code == 0

    def test_init_file_is_valid_toml(self, tmp_path, monkeypatch):
        import tomllib

        monkeypatch.chdir(tmp_path)
        runner.invoke(app, ["config", "init"])
        content = (tmp_path / ".verdis.toml").read_text()
        data = tomllib.loads(content)
        assert "models" in data


class TestConfigValidate:
    def test_validate_valid_config(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".verdis.toml").write_text('[models]\ndefault_model = "test-model"\n')
        result = runner.invoke(
            app, ["config", "validate", "--file", str(tmp_path / ".verdis.toml")]
        )
        assert result.exit_code == 0

    def test_validate_invalid_config(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".verdis.toml").write_text("[models]\ninference_timeout = 9999\n")
        result = runner.invoke(
            app, ["config", "validate", "--file", str(tmp_path / ".verdis.toml")]
        )
        assert result.exit_code == 1

    def test_validate_missing_file(self):
        result = runner.invoke(app, ["config", "validate", "--file", "/nonexistent/.verdis.toml"])
        assert result.exit_code == 1

    def test_validate_malformed_toml(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        bad = tmp_path / ".verdis.toml"
        bad.write_text("this is not [valid toml\n")
        result = runner.invoke(app, ["config", "validate", "--file", str(bad)])
        assert result.exit_code == 1
