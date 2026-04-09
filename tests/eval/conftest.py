"""Conftest for evaluation tests — DeepEval/RAGAS setup, Ollama skip markers."""

from __future__ import annotations

from pathlib import Path

import pytest

from verdis.config.settings import get_config

EVAL_FIXTURES_DIR = Path(__file__).parent / "fixtures"


def get_eval_model() -> str:
    """Return the model name for evaluation judge LLM, from config.

    Falls back to the same default as ModelsConfig.fallback_model
    if config loading fails (e.g., missing TOML file).
    """
    try:
        cfg = get_config()
        return cfg.models.fallback_model
    except (OSError, FileNotFoundError):
        return "qwen3:4b"


@pytest.fixture
def ollama_available():
    """Skip test if Ollama is not running locally."""
    import httpx

    try:
        r = httpx.get("http://localhost:11434/api/tags", timeout=5)
        if r.status_code != 200:
            pytest.skip("Ollama not running")
    except Exception:
        pytest.skip("Ollama not running")
    return True


@pytest.fixture
def eval_fixtures_dir() -> Path:
    """Return the path to the evaluation fixtures directory."""
    return EVAL_FIXTURES_DIR


@pytest.fixture
def eval_goldens(eval_fixtures_dir: Path) -> list[dict]:
    """Load evaluation golden dataset from manifest."""
    import json

    manifest_path = eval_fixtures_dir / "manifest.json"
    if not manifest_path.exists():
        pytest.skip("Evaluation dataset not available")
    return json.loads(manifest_path.read_text())["goldens"]
