"""DeepEval G-Eval custom metrics for domain-specific Verdis evaluation.

Custom metrics for code analysis quality: code relevance, severity accuracy,
and actionability. Requires live Ollama + deepeval[eval].

Run with: uv run pytest tests/eval/test_geval_custom.py -m eval --timeout=300 -v
"""

from __future__ import annotations

import pytest

deepeval = pytest.importorskip("deepeval")

from deepeval.metrics import GEval  # noqa: E402
from deepeval.test_case import LLMTestCase, LLMTestCaseParams  # noqa: E402

pytestmark = [pytest.mark.eval, pytest.mark.slow, pytest.mark.timeout(300)]

# ---------------------------------------------------------------------------
# Test cases — representative Verdis analysis outputs
# ---------------------------------------------------------------------------

SQL_INJECTION_CODE = """\
import sqlite3

def get_user(user_id):
    conn = sqlite3.connect("db.sqlite")
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
    return cursor.fetchone()
"""

SQL_INJECTION_FINDING = (
    "[CRITICAL] SQL Injection on line 6: user_id is directly interpolated "
    "into the SQL query via f-string in get_user(). An attacker can inject "
    "arbitrary SQL by passing a crafted user_id value. "
    "Fix: Use parameterized queries — "
    "cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))"
)

BARE_EXCEPT_CODE = """\
def risky_operation():
    try:
        value = 1 / 0
    except:
        pass
"""

BARE_EXCEPT_FINDING = (
    "[MEDIUM] Bare except clause on line 4 in risky_operation(): catches all "
    "exceptions including SystemExit and KeyboardInterrupt, silently swallowing "
    "errors. Fix: Use 'except Exception as e:' and log the error with "
    "structlog.get_logger().error('operation_failed', error=str(e))"
)


def _make_case(code: str, finding: str) -> LLMTestCase:
    return LLMTestCase(
        input=f"Analyze this Python code for issues:\n{code}",
        actual_output=finding,
    )


def _make_code_relevance() -> GEval:
    from tests.eval.conftest import get_deepeval_model

    return GEval(
        name="Code Relevance",
        criteria=(
            "Does the finding reference valid code constructs (function names, "
            "variable names, line numbers, language-specific patterns) from the "
            "input code? A finding that discusses code not present in the input "
            "should score 0."
        ),
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        model=get_deepeval_model(),
        strict_mode=True,
        threshold=0.8,
    )


def _make_severity_accuracy() -> GEval:
    from tests.eval.conftest import get_deepeval_model

    return GEval(
        name="Severity Accuracy",
        criteria=(
            "Does the severity rating match the actual impact of the issue? "
            "CRITICAL should only be used for exploitable security vulnerabilities "
            "with direct data/system compromise risk. HIGH for significant security "
            "or reliability issues. MEDIUM for code quality concerns. LOW/INFO for "
            "style or minor improvements."
        ),
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        model=get_deepeval_model(),
        strict_mode=True,
        threshold=0.8,
    )


def _make_actionability() -> GEval:
    from tests.eval.conftest import get_deepeval_model

    return GEval(
        name="Actionability",
        criteria=(
            "Does the finding provide a clear, specific remediation step that a "
            "developer could directly implement? It should include a concrete code "
            "fix or a specific change to make, not just a vague suggestion like "
            "'consider improving this'."
        ),
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        model=get_deepeval_model(),
        strict_mode=True,
        threshold=0.8,
    )


@pytest.mark.asyncio
async def test_geval_code_relevance(ollama_available) -> None:
    """Findings must reference actual code constructs from the input."""
    metric = _make_code_relevance()
    test_case = _make_case(SQL_INJECTION_CODE, SQL_INJECTION_FINDING)
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.8, f"Code relevance {metric.score}: {metric.reason}"


@pytest.mark.asyncio
async def test_geval_severity_accuracy(ollama_available) -> None:
    """Severity ratings must match the actual impact of the issue."""
    metric = _make_severity_accuracy()
    test_case = _make_case(SQL_INJECTION_CODE, SQL_INJECTION_FINDING)
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.8, f"Severity accuracy {metric.score}: {metric.reason}"


@pytest.mark.asyncio
async def test_geval_actionability(ollama_available) -> None:
    """Findings must provide clear, specific remediation steps."""
    metric = _make_actionability()
    test_case = _make_case(BARE_EXCEPT_CODE, BARE_EXCEPT_FINDING)
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.8, f"Actionability {metric.score}: {metric.reason}"


@pytest.mark.asyncio
async def test_geval_all_metrics_on_quality_finding(ollama_available) -> None:
    """All G-Eval metrics should pass on a well-formed finding."""
    test_case = _make_case(SQL_INJECTION_CODE, SQL_INJECTION_FINDING)
    metrics = [_make_code_relevance(), _make_severity_accuracy(), _make_actionability()]
    for metric in metrics:
        await metric.a_measure(test_case)
        assert metric.score is not None
        assert metric.score >= 0.7, f"{metric.name} failed: {metric.score}"
