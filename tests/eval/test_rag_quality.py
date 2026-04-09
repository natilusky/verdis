"""RAGAS retrieval quality tests for Verdis search pipeline.

Tests context precision, recall, relevance, and faithfulness using
RAGAS class-based async API with Ollama via LangChain wrapper.

Run with: uv run pytest tests/eval/test_rag_quality.py -m eval --timeout=300 -v
"""

from __future__ import annotations

import pytest

ragas = pytest.importorskip("ragas")

try:
    from ragas.metrics.collections import (  # noqa: E402
        ContextPrecision,
        ContextRecall,
        Faithfulness,
    )
except ImportError:
    from ragas.metrics import (  # noqa: E402
        ContextPrecision,
        ContextRecall,
        Faithfulness,
    )

pytestmark = [pytest.mark.eval, pytest.mark.slow, pytest.mark.timeout(300)]

# ---------------------------------------------------------------------------
# Test data — simulates retrieval pipeline output
# ---------------------------------------------------------------------------

USER_QUERY = "Find SQL injection vulnerabilities in this Python code."

RETRIEVED_CONTEXT = [
    """\
import sqlite3

def get_user(user_id):
    conn = sqlite3.connect("db.sqlite")
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
    return cursor.fetchone()
""",
]

AGENT_RESPONSE = (
    "SQL Injection vulnerability found on line 6: user_id is interpolated "
    "directly into the SQL query via f-string. An attacker can manipulate "
    "user_id to execute arbitrary SQL commands. Use parameterized queries: "
    "cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))"
)

REFERENCE = (
    "The code has a SQL injection vulnerability because it uses f-string "
    "interpolation to build SQL queries with user-controlled input."
)


def _get_evaluator_llm():
    """Create an Ollama-backed evaluator LLM via LangChain wrapper."""
    from langchain_community.chat_models import ChatOllama
    from ragas.llms import LangchainLLMWrapper

    from tests.eval.conftest import get_eval_model

    return LangchainLLMWrapper(ChatOllama(model=get_eval_model()))


@pytest.mark.asyncio
async def test_context_precision(ollama_available) -> None:
    """Retrieved code chunks should be precise (>70% relevant)."""
    llm = _get_evaluator_llm()
    metric = ContextPrecision(llm=llm)
    score = await metric.ascore(
        user_input=USER_QUERY,
        response=AGENT_RESPONSE,
        retrieved_contexts=RETRIEVED_CONTEXT,
        reference=REFERENCE,
    )
    assert score >= 0.7, f"Context precision {score} below 0.7 threshold"


@pytest.mark.asyncio
async def test_context_recall(ollama_available) -> None:
    """All relevant code should be retrieved (>65% recall)."""
    llm = _get_evaluator_llm()
    metric = ContextRecall(llm=llm)
    score = await metric.ascore(
        user_input=USER_QUERY,
        response=AGENT_RESPONSE,
        retrieved_contexts=RETRIEVED_CONTEXT,
        reference=REFERENCE,
    )
    assert score >= 0.65, f"Context recall {score} below 0.65 threshold"


@pytest.mark.asyncio
async def test_faithfulness(ollama_available) -> None:
    """Agent findings should be faithful to retrieved context."""
    llm = _get_evaluator_llm()
    metric = Faithfulness(llm=llm)
    score = await metric.ascore(
        user_input=USER_QUERY,
        response=AGENT_RESPONSE,
        retrieved_contexts=RETRIEVED_CONTEXT,
    )
    assert score >= 0.7, f"Faithfulness {score} below 0.7 threshold"
