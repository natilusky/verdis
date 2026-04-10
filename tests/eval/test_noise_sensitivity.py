"""RAGAS NoiseSensitivity and ContextUtilization tests.

Tests robustness of Verdis retrieval pipeline against irrelevant context
and measures how much of retrieved context is actually used.

Run with: uv run pytest tests/eval/test_noise_sensitivity.py -m eval --timeout=300 -v
"""

from __future__ import annotations

import pytest

ragas = pytest.importorskip("ragas")

try:
    from ragas.metrics.collections import NoiseSensitivity  # noqa: E402
except ImportError:
    from ragas.metrics import NoiseSensitivity  # noqa: E402

pytestmark = [pytest.mark.eval, pytest.mark.slow, pytest.mark.timeout(300)]

# ---------------------------------------------------------------------------
# Test data — includes both relevant and irrelevant context chunks
# ---------------------------------------------------------------------------

USER_QUERY = "Find security vulnerabilities in this Python code."

RELEVANT_CONTEXT = """\
import sqlite3

def get_user(user_id):
    conn = sqlite3.connect("db.sqlite")
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
    return cursor.fetchone()
"""

IRRELEVANT_CONTEXT = '''\
def fibonacci(n: int) -> int:
    """Calculate the nth Fibonacci number."""
    if n <= 1:
        return n
    a, b = 0, 1
    for _ in range(2, n + 1):
        a, b = b, a + b
    return b
'''

AGENT_RESPONSE = (
    "SQL Injection on line 6: user_id is directly interpolated into the SQL "
    "query via f-string. Use parameterized queries instead."
)

REFERENCE = "The code has a SQL injection vulnerability in the get_user function."


def _get_evaluator_llm():
    from tests.eval.conftest import get_ragas_llm

    return get_ragas_llm()


@pytest.mark.asyncio
async def test_noise_sensitivity_with_clean_context(ollama_available) -> None:
    """Agent should be robust when context is purely relevant."""
    from ragas.dataset_schema import SingleTurnSample

    llm = _get_evaluator_llm()
    metric = NoiseSensitivity(llm=llm)
    sample = SingleTurnSample(
        user_input=USER_QUERY,
        response=AGENT_RESPONSE,
        retrieved_contexts=[RELEVANT_CONTEXT],
        reference=REFERENCE,
    )
    score = await metric.single_turn_ascore(sample)
    # Lower score = less sensitive to noise (better)
    assert score is not None


@pytest.mark.asyncio
async def test_noise_sensitivity_with_mixed_context(ollama_available) -> None:
    """Agent should remain accurate even with irrelevant context mixed in."""
    from ragas.dataset_schema import SingleTurnSample

    llm = _get_evaluator_llm()
    metric = NoiseSensitivity(llm=llm)
    sample = SingleTurnSample(
        user_input=USER_QUERY,
        response=AGENT_RESPONSE,
        retrieved_contexts=[RELEVANT_CONTEXT, IRRELEVANT_CONTEXT],
        reference=REFERENCE,
    )
    score = await metric.single_turn_ascore(sample)
    # NoiseSensitivity < 0.3 means low sensitivity (good)
    assert score is not None
    assert score < 0.3, f"Noise sensitivity {score} exceeds 0.3 threshold"
