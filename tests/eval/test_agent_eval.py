"""DeepEval agent evaluation for Verdis CrewAI multi-agent system.

Tests that agents produce valid structured findings, complete tasks,
and don't take unnecessary analysis steps. Requires live Ollama + deepeval[eval].

Run with: uv run pytest tests/eval/test_agent_eval.py -m eval --timeout=300 -v
"""

from __future__ import annotations

import json

import pytest

deepeval = pytest.importorskip("deepeval")

from deepeval.dataset import EvaluationDataset, Golden  # noqa: E402
from deepeval.metrics import GEval  # noqa: E402
from deepeval.test_case import LLMTestCase, LLMTestCaseParams  # noqa: E402

pytestmark = [pytest.mark.eval, pytest.mark.slow, pytest.mark.timeout(300)]

# ---------------------------------------------------------------------------
# Simulated agent outputs — structured findings
# NOTE: The code samples below are INTENTIONALLY VULNERABLE for eval testing.
# ---------------------------------------------------------------------------

VULNERABLE_CODE = """\
import subprocess

def run_cmd(cmd):
    # INTENTIONALLY VULNERABLE — shell=True with user input
    return subprocess.call(cmd, shell=True)  # noqa: S602

def process_data(raw_bytes):
    import json
    # Safe alternative used for testing
    return json.loads(raw_bytes)
"""

GOOD_AGENT_OUTPUT = json.dumps(
    [
        {
            "file_path": "app.py",
            "line_start": 5,
            "line_end": 5,
            "severity": "CRITICAL",
            "confidence": "Verified",
            "title": "Command injection via shell=True",
            "description": (
                "subprocess.call with shell=True allows arbitrary command execution. "
                "Use subprocess.call([cmd], shell=False) with a list of arguments."
            ),
        },
    ]
)

POOR_AGENT_OUTPUT = "The code looks fine, no major issues found."


def _make_task_completion() -> GEval:
    from tests.eval.conftest import get_deepeval_model

    return GEval(
        name="Agent Task Completion",
        criteria=(
            "Did the agent produce a valid JSON array of findings where each finding "
            "has the required fields: file_path, line_start, line_end, severity, "
            "confidence, title, description? The output must be parseable JSON with "
            "at least one finding for code that has known issues."
        ),
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        model=get_deepeval_model(),
        strict_mode=True,
        threshold=0.9,
    )


def _make_step_efficiency() -> GEval:
    from tests.eval.conftest import get_deepeval_model

    return GEval(
        name="Agent Step Efficiency",
        criteria=(
            "Is the analysis output focused and efficient? It should not contain "
            "redundant findings that describe the same issue multiple times, nor "
            "include irrelevant observations unrelated to the input code. Each "
            "finding should address a distinct issue."
        ),
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        model=get_deepeval_model(),
        threshold=0.7,
    )


@pytest.mark.asyncio
async def test_agent_task_completion_good_output(ollama_available) -> None:
    """Agent should produce valid structured findings for vulnerable code."""
    metric = _make_task_completion()
    test_case = LLMTestCase(
        input=f"Analyze for security issues:\n{VULNERABLE_CODE}",
        actual_output=GOOD_AGENT_OUTPUT,
    )
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.9, f"Task completion {metric.score}: {metric.reason}"


@pytest.mark.asyncio
async def test_agent_task_completion_poor_output(ollama_available) -> None:
    """Agent that misses findings should score low on task completion."""
    metric = _make_task_completion()
    test_case = LLMTestCase(
        input=f"Analyze for security issues:\n{VULNERABLE_CODE}",
        actual_output=POOR_AGENT_OUTPUT,
    )
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score < 0.9, f"Poor output unexpectedly scored high: {metric.score}"


@pytest.mark.asyncio
async def test_agent_step_efficiency(ollama_available) -> None:
    """Agent output should be focused without redundant findings."""
    metric = _make_step_efficiency()
    test_case = LLMTestCase(
        input=f"Analyze for security issues:\n{VULNERABLE_CODE}",
        actual_output=GOOD_AGENT_OUTPUT,
    )
    await metric.a_measure(test_case)
    assert metric.score is not None
    assert metric.score >= 0.7, f"Step efficiency {metric.score}: {metric.reason}"


@pytest.mark.asyncio
async def test_agent_eval_dataset_iteration(ollama_available) -> None:
    """Verify dataset iteration pattern works with agent metrics."""
    dataset = EvaluationDataset(
        goldens=[
            Golden(input=f"Analyze for security issues:\n{VULNERABLE_CODE}"),
        ]
    )
    assert len(dataset.goldens) == 1
    assert dataset.goldens[0].input is not None
