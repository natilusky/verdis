"""Tests for verdis models CLI commands."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from typer.testing import CliRunner
from verdis.cli.main import app
from verdis.llm.ollama_client import ModelInfo, OllamaConnectionError

runner = CliRunner()


def _mock_config() -> MagicMock:
    """Create a mock VerdisConfig with default model names."""
    cfg = MagicMock()
    cfg.models.default_model = "qwen2.5-coder:14b"
    cfg.models.fallback_model = "qwen3:4b"
    return cfg


def _make_model(name: str, size: int = 5_000_000_000) -> ModelInfo:
    """Helper to create a ModelInfo instance."""
    return ModelInfo(
        name=name,
        size=size,
        digest="abc123",
        modified_at="2025-01-15T10:00:00Z",
    )


class TestModelsList:
    def test_list_shows_models(self) -> None:
        mock_models = [
            _make_model("qwen2.5-coder:14b", 9_000_000_000),
            _make_model("qwen3:4b", 2_500_000_000),
        ]
        with (
            patch(
                "verdis.cli.models.OllamaClient.list_models",
                new_callable=AsyncMock,
                return_value=mock_models,
            ),
            patch(
                "verdis.cli.models.OllamaClient.close",
                new_callable=AsyncMock,
            ),
        ):
            result = runner.invoke(app, ["models", "list"])
        assert result.exit_code == 0
        assert "qwen2.5-coder:14b" in result.output
        assert "qwen3:4b" in result.output
        assert "2 model(s) installed" in result.output

    def test_list_shows_sizes(self) -> None:
        mock_models = [_make_model("test-model", 3_500_000_000)]
        with (
            patch(
                "verdis.cli.models.OllamaClient.list_models",
                new_callable=AsyncMock,
                return_value=mock_models,
            ),
            patch(
                "verdis.cli.models.OllamaClient.close",
                new_callable=AsyncMock,
            ),
        ):
            result = runner.invoke(app, ["models", "list"])
        assert result.exit_code == 0
        assert "3.3 GB" in result.output

    def test_list_empty(self) -> None:
        with (
            patch(
                "verdis.cli.models.OllamaClient.list_models",
                new_callable=AsyncMock,
                return_value=[],
            ),
            patch(
                "verdis.cli.models.OllamaClient.close",
                new_callable=AsyncMock,
            ),
        ):
            result = runner.invoke(app, ["models", "list"])
        assert result.exit_code == 0
        assert "No models installed" in result.output

    def test_list_connection_error(self) -> None:
        with (
            patch(
                "verdis.cli.models.OllamaClient.list_models",
                new_callable=AsyncMock,
                side_effect=OllamaConnectionError("http://localhost:11434"),
            ),
            patch(
                "verdis.cli.models.OllamaClient.close",
                new_callable=AsyncMock,
            ),
        ):
            result = runner.invoke(app, ["models", "list"])
        assert result.exit_code == 1


class TestModelsCheck:
    def test_check_all_present(self) -> None:
        mock_models = [
            _make_model("qwen2.5-coder:14b"),
            _make_model("qwen3:4b"),
        ]
        with (
            patch(
                "verdis.cli.models.OllamaClient.list_models",
                new_callable=AsyncMock,
                return_value=mock_models,
            ),
            patch(
                "verdis.cli.models.OllamaClient.close",
                new_callable=AsyncMock,
            ),
            patch(
                "verdis.cli.models.VerdisConfig",
                return_value=_mock_config(),
            ),
        ):
            result = runner.invoke(app, ["models", "check"])
        assert result.exit_code == 0
        assert "installed" in result.output
        assert "All configured models are installed" in result.output

    def test_check_some_missing(self) -> None:
        mock_models = [_make_model("qwen2.5-coder:14b")]
        with (
            patch(
                "verdis.cli.models.OllamaClient.list_models",
                new_callable=AsyncMock,
                return_value=mock_models,
            ),
            patch(
                "verdis.cli.models.OllamaClient.close",
                new_callable=AsyncMock,
            ),
            patch(
                "verdis.cli.models.VerdisConfig",
                return_value=_mock_config(),
            ),
        ):
            result = runner.invoke(app, ["models", "check"], input="n\n")
        assert result.exit_code == 0
        assert "missing" in result.output
        assert "1 model(s) missing" in result.output

    def test_check_connection_error(self) -> None:
        with (
            patch(
                "verdis.cli.models.OllamaClient.list_models",
                new_callable=AsyncMock,
                side_effect=OllamaConnectionError("http://localhost:11434"),
            ),
            patch(
                "verdis.cli.models.OllamaClient.close",
                new_callable=AsyncMock,
            ),
            patch(
                "verdis.cli.models.VerdisConfig",
                return_value=_mock_config(),
            ),
        ):
            result = runner.invoke(app, ["models", "check"])
        assert result.exit_code == 1

    def test_check_shows_roles(self) -> None:
        mock_models = [
            _make_model("qwen2.5-coder:14b"),
            _make_model("qwen3:4b"),
        ]
        with (
            patch(
                "verdis.cli.models.OllamaClient.list_models",
                new_callable=AsyncMock,
                return_value=mock_models,
            ),
            patch(
                "verdis.cli.models.OllamaClient.close",
                new_callable=AsyncMock,
            ),
            patch(
                "verdis.cli.models.VerdisConfig",
                return_value=_mock_config(),
            ),
        ):
            result = runner.invoke(app, ["models", "check"])
        assert result.exit_code == 0
        assert "default" in result.output
        assert "fallback" in result.output
