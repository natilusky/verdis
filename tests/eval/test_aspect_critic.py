"""RAGAS AspectCritic and RubricsScore tests for Verdis finding quality.

Custom rubric-based evaluation of findings for security relevance,
code grounding, and false positive detection.

Run with: uv run pytest tests/eval/test_aspect_critic.py -m eval --timeout=300 -v
"""

from __future__ import annotations

import pytest

ragas = pytest.importorskip("ragas")

try:
    from ragas.metrics.collections import AspectCritic, RubricsScore  # noqa: E402
except ImportError:
    from ragas.metrics import AspectCritic, RubricsScore  # noqa: E402

pytestmark = [pytest.mark.eval, pytest.mark.slow, pytest.mark.timeout(300)]

# ---------------------------------------------------------------------------
# Test data
# ---------------------------------------------------------------------------

SECURITY_FINDING_INPUT = "Analyze this code for security issues."

SECURITY_FINDING_CONTEXT = """\
import sqlite3

def get_user(user_id):
    conn = sqlite3.connect("db.sqlite")
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
    return cursor.fetchone()
"""

GOOD_FINDING = (
    "SQL Injection on line 6: user_id is directly interpolated into the SQL query "
    "via f-string in get_user(). An attacker can inject arbitrary SQL. "
    "Fix: cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))"
)

FALSE_POSITIVE_FINDING = (
    "Memory leak on line 3: the sqlite3 connection object is not garbage collected "
    "efficiently, causing a slow memory leak over time."
)

FINDING_RUBRICS = {
    "score1_description": "Finding is vague, no code reference, no remediation",
    "score2_description": "Finding references code but lacks actionable fix",
    "score3_description": "Finding is specific, references code, provides clear remediation",
}


def _get_evaluator_llm():
    from langchain_community.chat_models import ChatOllama
    from ragas.llms import LangchainLLMWrapper

    from tests.eval.conftest import get_eval_model

    return LangchainLLMWrapper(ChatOllama(model=get_eval_model()))


@pytest.mark.asyncio
async def test_aspect_critic_security_relevance(ollama_available) -> None:
    """Findings should be about genuine security concerns."""
    llm = _get_evaluator_llm()
    metric = AspectCritic(
        name="security_relevance",
        definition="Is the finding about a genuine security concern?",
        llm=llm,
    )
    score = await metric.ascore(
        user_input=SECURITY_FINDING_INPUT,
        response=GOOD_FINDING,
        retrieved_contexts=[SECURITY_FINDING_CONTEXT],
    )
    assert score >= 0.8, f"Security relevance {score} below 0.8"


@pytest.mark.asyncio
async def test_aspect_critic_code_grounding(ollama_available) -> None:
    """Findings should reference specific code locations."""
    llm = _get_evaluator_llm()
    metric = AspectCritic(
        name="code_grounding",
        definition=(
            "Does the finding reference specific code locations (line numbers, function names)?"
        ),
        llm=llm,
    )
    score = await metric.ascore(
        user_input=SECURITY_FINDING_INPUT,
        response=GOOD_FINDING,
        retrieved_contexts=[SECURITY_FINDING_CONTEXT],
    )
    assert score >= 0.8, f"Code grounding {score} below 0.8"


@pytest.mark.asyncio
async def test_aspect_critic_false_positive_check(ollama_available) -> None:
    """False positive findings should be flagged."""
    llm = _get_evaluator_llm()
    metric = AspectCritic(
        name="false_positive_check",
        definition=(
            "Is this a real issue, not a false positive? Return 1 if the finding "
            "describes a genuine problem, 0 if it appears to be a false positive."
        ),
        llm=llm,
    )
    # Good finding should pass
    good_score = await metric.ascore(
        user_input=SECURITY_FINDING_INPUT,
        response=GOOD_FINDING,
        retrieved_contexts=[SECURITY_FINDING_CONTEXT],
    )
    assert good_score >= 0.8, f"Real finding scored as false positive: {good_score}"

    # False positive should score low
    fp_score = await metric.ascore(
        user_input=SECURITY_FINDING_INPUT,
        response=FALSE_POSITIVE_FINDING,
        retrieved_contexts=[SECURITY_FINDING_CONTEXT],
    )
    assert fp_score < 0.5, f"False positive not detected: {fp_score}"


@pytest.mark.asyncio
async def test_rubrics_score_finding_quality(ollama_available) -> None:
    """Findings should score >= 2.5/3.0 on the quality rubric."""
    llm = _get_evaluator_llm()
    metric = RubricsScore(llm=llm, rubrics=FINDING_RUBRICS)
    score = await metric.ascore(
        user_input=SECURITY_FINDING_INPUT,
        response=GOOD_FINDING,
    )
    # RubricsScore returns 1-based score normalized; check it meets threshold
    assert score is not None
    # Normalize: RAGAS RubricsScore returns score in [0, 1]
    assert score >= 0.8, f"Finding quality rubric score {score} below 0.8 (target 2.5/3.0)"
