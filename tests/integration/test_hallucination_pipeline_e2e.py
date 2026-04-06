"""End-to-end test for the hallucination mitigation pipeline."""

from __future__ import annotations

import pytest
from verdis.models.finding import Finding
from verdis.validation.pipeline import HallucinationPipeline, PipelineConfig

REAL_PYTHON_CODE = '''\
"""User authentication module."""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass


@dataclass
class User:
    """A user with hashed password."""

    username: str
    password_hash: str
    salt: str

    @classmethod
    def create(cls, username: str, password: str) -> User:
        salt = secrets.token_hex(16)
        hashed = hashlib.sha256((password + salt).encode()).hexdigest()
        return cls(username=username, password_hash=hashed, salt=salt)

    def verify_password(self, password: str) -> bool:
        hashed = hashlib.sha256((password + self.salt).encode()).hexdigest()
        return hashed == self.password_hash
'''


def test_grounded_finding_survives():
    """A finding referencing real code should pass all layers."""
    pipeline = HallucinationPipeline(PipelineConfig(min_confidence=0.2))
    finding = Finding(
        file_path="src/auth.py",
        line_start=21,
        line_end=24,
        severity="HIGH",
        confidence="Likely",
        title="Weak hashing in User.create",
        description="SHA-256 is not suitable for password hashing. Use bcrypt or argon2.",
        evidence="hashlib.sha256((password + salt).encode()).hexdigest()",
    )
    results, metrics = pipeline.validate([finding], REAL_PYTHON_CODE, "python")
    assert len(results) == 1
    assert results[0].confidence_score > 0.4
    assert results[0].validation_signals["ast_grounding"] > 0.5
    assert metrics.rejected_count == 0


def test_hallucinated_finding_filtered():
    """A finding with fabricated references should be rejected or penalized."""
    pipeline = HallucinationPipeline(PipelineConfig(min_confidence=0.5))
    finding = Finding(
        file_path="src/auth.py",
        line_start=50,
        line_end=55,
        severity="CRITICAL",
        confidence="Verified",
        title="SQL injection in authenticate_user",
        description="The authenticate_user function is vulnerable to SQL injection via the login query",
        evidence="cursor.execute(f'SELECT * FROM users WHERE name={username}')",
    )
    results, metrics = pipeline.validate([finding], REAL_PYTHON_CODE, "python")
    if results:
        assert results[0].confidence_score < 0.5
    else:
        assert metrics.rejected_count == 1


def test_pipeline_metrics_complete():
    """Pipeline metrics contain all expected layer scores."""
    pipeline = HallucinationPipeline(PipelineConfig())
    finding = Finding(
        file_path="src/auth.py",
        line_start=10,
        line_end=16,
        severity="MEDIUM",
        confidence="Likely",
        title="Missing __slots__ on User dataclass",
        description="User dataclass could use __slots__ for memory efficiency",
    )
    results, metrics = pipeline.validate([finding], REAL_PYTHON_CODE, "python")
    assert "ast_grounding" in metrics.layer_scores
    assert "evidence_grounding" in metrics.layer_scores
    assert "heuristics" in metrics.layer_scores
    assert metrics.total_input == 1
