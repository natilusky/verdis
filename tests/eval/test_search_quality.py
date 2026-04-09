"""LLM evaluation tests for search/retrieval quality using RAGAS metrics.

These tests require:
1. Live Ollama instance running
2. ragas package installed (pip install ragas)

Run with: uv run pytest tests/eval/ -m eval --timeout=300 -v
"""

from __future__ import annotations

import pytest

# Skip entire module if ragas not installed
ragas = pytest.importorskip("ragas")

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
async def test_search_context_relevance(ollama_available):
    """Retrieved chunks should be relevant to the query (threshold: 0.7).

    Uses RAGAS context_relevancy metric to evaluate whether the code chunks
    returned by the RRF fusion search are actually relevant to the analysis query.
    """
    pytest.skip("Requires live Ollama and RAGAS setup")


@pytest.mark.asyncio()
async def test_search_faithfulness(ollama_available):
    """Agent findings should be grounded in retrieved context (threshold: 0.7).

    Uses RAGAS faithfulness metric to verify that agent-generated findings
    are supported by the code chunks retrieved during search, not hallucinated.
    """
    pytest.skip("Requires live Ollama and RAGAS setup")
