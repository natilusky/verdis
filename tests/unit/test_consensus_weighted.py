"""Tests for weighted consensus voting."""

from __future__ import annotations

import pytest
from verdis.agents.consensus import ConsensusVoter
from verdis.models.finding import Finding


def _make_finding(**kwargs):
    defaults = {
        "file_path": "src/main.py",
        "line_start": 10,
        "line_end": 15,
        "severity": "MEDIUM",
        "confidence": "Likely",
        "title": "Test finding",
        "description": "Description",
        "agent_name": "CTO Advisor",
    }
    defaults.update(kwargs)
    return Finding(**defaults)


def test_weighted_vote_security_agent_higher():
    """SecOps findings get higher consensus scores."""
    voter = ConsensusVoter(line_tolerance=2)
    findings = [
        _make_finding(agent_name="SecOps Agent", severity="HIGH"),
        _make_finding(agent_name="CTO Advisor", severity="MEDIUM"),
    ]
    results = voter.vote(findings)
    assert len(results) == 1
    assert results[0].consensus is True
    assert results[0].severity == "HIGH"


def test_consensus_score_populated():
    voter = ConsensusVoter(line_tolerance=2)
    findings = [
        _make_finding(agent_name="CTO Advisor"),
        _make_finding(agent_name="SecOps Agent"),
        _make_finding(agent_name="QA Advisor"),
    ]
    results = voter.vote(findings)
    assert len(results) == 1
    assert results[0].validation_signals.get("consensus_score", 0) > 0


def test_single_agent_no_consensus():
    voter = ConsensusVoter()
    findings = [_make_finding(agent_name="CTO Advisor")]
    results = voter.vote(findings)
    assert len(results) == 1
    assert results[0].consensus is False
