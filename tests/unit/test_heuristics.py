"""Tests for heuristic validation checks."""

from __future__ import annotations

import pytest
from verdis.models.finding import Finding
from verdis.validation.heuristics import HeuristicChecker, HeuristicResult

SAMPLE_PYTHON = """\
import os
import json
from pathlib import Path


def load_config(path: str) -> dict:
    with open(path) as f:
        return json.load(f)
"""


@pytest.fixture
def checker() -> HeuristicChecker:
    return HeuristicChecker()


def _make_finding(**kwargs):
    defaults = {
        "file_path": "src/config.py",
        "line_start": 7,
        "line_end": 9,
        "severity": "MEDIUM",
        "confidence": "Likely",
        "title": "Unsafe file handling",
        "description": "The load_config function opens files without error handling",
    }
    defaults.update(kwargs)
    return Finding(**defaults)


def test_valid_python_syntax(checker):
    finding = _make_finding()
    result = checker.check(finding, SAMPLE_PYTHON, "python")
    assert result.syntax_valid is True


def test_invalid_evidence_syntax(checker):
    finding = _make_finding(evidence="def foo(:\n    pass")
    result = checker.check(finding, SAMPLE_PYTHON, "python")
    assert result.evidence_syntax_valid is False


def test_valid_evidence_syntax(checker):
    finding = _make_finding(evidence="def foo():\n    pass")
    result = checker.check(finding, SAMPLE_PYTHON, "python")
    assert result.evidence_syntax_valid is True


def test_empty_evidence_passes(checker):
    finding = _make_finding(evidence="")
    result = checker.check(finding, SAMPLE_PYTHON, "python")
    assert result.evidence_syntax_valid is True


def test_import_exists_in_source(checker):
    finding = _make_finding(description="The json module usage is problematic")
    result = checker.check(finding, SAMPLE_PYTHON, "python")
    assert result.imports_valid is True


def test_score_range(checker):
    finding = _make_finding()
    result = checker.check(finding, SAMPLE_PYTHON, "python")
    assert 0.0 <= result.score <= 1.0
