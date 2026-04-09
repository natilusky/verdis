"""DeepEval built-in metric tests for Verdis finding quality.

Tests that LLM-generated findings are grounded in code, relevant,
and faithfully represent the evidence. Requires live Ollama + deepeval[eval].

Run with: uv run pytest tests/eval/test_hallucination.py -m eval --timeout=300 -v
"""

from __future__ import annotations

import pytest

deepeval = pytest.importorskip("deepeval")

from deepeval.metrics import (  # noqa: E402
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    FaithfulnessMetric,
    HallucinationMetric,
)
from deepeval.test_case import LLMTestCase  # noqa: E402

pytestmark = [pytest.mark.eval, pytest.mark.slow, pytest.mark.timeout(300)]

# ---------------------------------------------------------------------------
# Sample data — simulates a Verdis analysis pipeline result
# ---------------------------------------------------------------------------

SAMPLE_CODE = """\
import sqlite3

def get_user(user_id):
    conn = sqlite3.connect("db.sqlite")
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
    return cursor.fetchone()
"""

SAMPLE_FINDING = (
    "SQL Injection vulnerability: user_id is interpolated directly into the SQL "
    "query string via f-string on line 6. An attacker can manipulate user_id to "
    "execute arbitrary SQL. Use parameterized queries: "
    "cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))"
)

EXPECTED_FINDING = (
    "The code uses f-string interpolation to build SQL queries, which is "
    "vulnerable to SQL injection attacks."
)


def _make_test_case() -> LLMTestCase:
    return LLMTestCase(
        input="Analyze this Python code for security vulnerabilities.",
        actual_output=SAMPLE_FINDING,
        expected_output=EXPECTED_FINDING,
        context=[SAMPLE_CODE],
        retrieval_context=[SAMPLE_CODE],
    )


@pytest.mark.asyncio
async def test_hallucination_metric(ollama_available) -> None:
    """Findings should be grounded in the provided code context (<15% hallucination)."""
    from tests.eval.conftest import get_deepeval_model

    metric = HallucinationMetric(threshold=0.85, model=get_deepeval_model())
    test_case = _make_test_case()
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.85, f"Hallucination score {metric.score} below threshold"


@pytest.mark.asyncio
async def test_faithfulness_metric(ollama_available) -> None:
    """Findings should be faithful to the evidence in retrieved context."""
    from tests.eval.conftest import get_deepeval_model

    metric = FaithfulnessMetric(threshold=0.7, model=get_deepeval_model())
    test_case = _make_test_case()
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.7, f"Faithfulness score {metric.score} below threshold"


@pytest.mark.asyncio
async def test_answer_relevancy_metric(ollama_available) -> None:
    """Findings should be relevant to the analysis question."""
    from tests.eval.conftest import get_deepeval_model

    metric = AnswerRelevancyMetric(threshold=0.7, model=get_deepeval_model())
    test_case = _make_test_case()
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.7, f"Relevancy score {metric.score} below threshold"


@pytest.mark.asyncio
async def test_contextual_recall_metric(ollama_available) -> None:
    """All relevant code should be retrieved for analysis."""
    from tests.eval.conftest import get_deepeval_model

    metric = ContextualRecallMetric(threshold=0.7, model=get_deepeval_model())
    test_case = _make_test_case()
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.7, f"Contextual recall {metric.score} below threshold"


@pytest.mark.asyncio
async def test_contextual_precision_metric(ollama_available) -> None:
    """Retrieved code context should be relevant to the finding."""
    from tests.eval.conftest import get_deepeval_model

    metric = ContextualPrecisionMetric(threshold=0.7, model=get_deepeval_model())
    test_case = _make_test_case()
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.7, f"Contextual precision {metric.score} below threshold"
