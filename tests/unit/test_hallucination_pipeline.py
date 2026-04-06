"""Tests for the HallucinationPipeline orchestrator."""

from __future__ import annotations

import pytest
from verdis.models.finding import Finding
from verdis.validation.pipeline import HallucinationPipeline, PipelineConfig, PipelineMetrics

SAMPLE_PYTHON = """\
import os


def process(path: str) -> bool:
    if not os.path.exists(path):
        return False
    return True
"""


@pytest.fixture
def pipeline():
    return HallucinationPipeline(PipelineConfig())


def _make_finding(**kwargs):
    defaults = {
        "file_path": "src/main.py",
        "line_start": 4,
        "line_end": 7,
        "severity": "MEDIUM",
        "confidence": "Likely",
        "title": "Missing error handling in process",
        "description": "The process function should handle OSError",
        "evidence": "os.path.exists(path)",
    }
    defaults.update(kwargs)
    return Finding(**defaults)


def test_valid_finding_passes_pipeline(pipeline):
    finding = _make_finding()
    results, metrics = pipeline.validate(
        findings=[finding], source_code=SAMPLE_PYTHON, language="python"
    )
    assert len(results) >= 1
    assert results[0].confidence_score > 0.0


def test_hallucinated_symbol_is_penalized(pipeline):
    good = _make_finding(title="Issue in process function")
    bad = _make_finding(
        title="Issue in nonexistent_func function", description="The nonexistent_func has a bug"
    )
    good_results, _ = pipeline.validate([good], SAMPLE_PYTHON, "python")
    bad_results, _ = pipeline.validate([bad], SAMPLE_PYTHON, "python")
    assert good_results[0].confidence_score > bad_results[0].confidence_score


def test_out_of_bounds_line_is_penalized(pipeline):
    finding = _make_finding(line_start=100, line_end=105)
    results, metrics = pipeline.validate([finding], SAMPLE_PYTHON, "python")
    assert results[0].confidence_score < 0.5


def test_metrics_are_populated(pipeline):
    finding = _make_finding()
    _, metrics = pipeline.validate([finding], SAMPLE_PYTHON, "python")
    assert metrics.total_input == 1
    assert metrics.total_output >= 0
    assert "ast_grounding" in metrics.layer_scores


def test_empty_input_returns_empty(pipeline):
    results, metrics = pipeline.validate([], SAMPLE_PYTHON, "python")
    assert results == []
    assert metrics.total_input == 0


def test_pipeline_config_threshold():
    strict = HallucinationPipeline(PipelineConfig(min_confidence=0.99))
    finding = _make_finding()
    results, _ = strict.validate([finding], SAMPLE_PYTHON, "python")
    assert len(results) <= 1
