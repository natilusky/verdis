"""Conftest for evaluation tests — DeepEval/RAGAS setup, Ollama skip markers."""

from __future__ import annotations

from pathlib import Path

import pytest

from verdis.config.settings import get_config

EVAL_FIXTURES_DIR = Path(__file__).parent / "fixtures"


def get_eval_model() -> str:
    """Return the model name for evaluation judge LLM, from config.

    Uses the default (primary) model for eval judging since it requires
    strong structured output capabilities. Falls back to the config
    default if config loading fails.
    """
    try:
        cfg = get_config()
        return cfg.models.default_model
    except Exception:
        return "qwen2.5-coder:14b"


def get_deepeval_model():
    """Return a DeepEval OllamaModel for use as judge in metrics."""
    from deepeval.models import OllamaModel

    return OllamaModel(model=get_eval_model())


def get_ragas_llm():
    """Return a RAGAS InstructorLLM backed by Ollama's OpenAI-compatible API."""
    from openai import AsyncOpenAI
    from ragas.llms import llm_factory

    client = AsyncOpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
    return llm_factory(get_eval_model(), client=client)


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
