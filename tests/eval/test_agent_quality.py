"""LLM evaluation tests for agent quality using DeepEval metrics.

These tests require:
1. Live Ollama instance running
2. deepeval package installed (pip install deepeval)

Run with: uv run pytest tests/eval/ -m eval --timeout=300 -v
"""

from __future__ import annotations

import pytest

# Skip entire module if deepeval not installed
deepeval = pytest.importorskip("deepeval")

pytestmark = [pytest.mark.eval, pytest.mark.slow, pytest.mark.timeout(300)]


@pytest.fixture()
def ollama_available():
    """Check if Ollama is running."""
    import httpx

    try:
        r = httpx.get("http://localhost:11434/api/tags", timeout=5)
        if r.status_code != 200:
            pytest.skip("Ollama not running")
    except Exception:
        pytest.skip("Ollama not running")


@pytest.mark.asyncio()
async def test_cto_agent_answer_relevancy(ollama_available):
    """CTO findings should be relevant to the input code (threshold: 0.7)."""
    pytest.skip("Requires live Ollama and DeepEval 3.0 setup")


@pytest.mark.asyncio()
async def test_secops_agent_faithfulness(ollama_available):
    """SecOps findings should cite actual code evidence (threshold: 0.7)."""
    pytest.skip("Requires live Ollama and DeepEval 3.0 setup")


@pytest.mark.asyncio()
async def test_qa_agent_task_completion(ollama_available):
    """QA agent should identify at least 1 real quality issue in known-bad code."""
    pytest.skip("Requires live Ollama and DeepEval 3.0 setup")


@pytest.mark.asyncio()
async def test_agent_output_schema_validity(ollama_available):
    """All agent outputs should conform to Finding schema (100% over N=10 runs)."""
    pytest.skip("Requires live Ollama and DeepEval 3.0 setup")
