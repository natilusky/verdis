"""Unit tests for three-pass finding deduplication."""

from __future__ import annotations

import pytest

from verdis.engine.dedup import (
    _cosine_similarity,
    dedup_exact,
    dedup_moved_code,
    dedup_semantic,
    deduplicate,
)
from verdis.models.finding import Finding


def _make_finding(**kwargs) -> Finding:
    defaults = {
        "file_path": "app.py",
        "line_start": 1,
        "line_end": 5,
        "severity": "HIGH",
        "confidence": "Likely",
        "title": "Test issue",
        "description": "A test finding",
        "evidence": "some code",
        "rule_id": "SEC001",
    }
    defaults.update(kwargs)
    return Finding(**defaults)


class TestDedupExact:
    def test_removes_exact_duplicates(self) -> None:
        f1 = _make_finding()
        f2 = _make_finding()  # Same fingerprint inputs
        result = dedup_exact([f1, f2])
        assert len(result) == 1

    def test_keeps_different_findings(self) -> None:
        f1 = _make_finding(rule_id="SEC001")
        f2 = _make_finding(rule_id="SEC002")
        result = dedup_exact([f1, f2])
        assert len(result) == 2

    def test_empty_input(self) -> None:
        assert dedup_exact([]) == []

    def test_single_finding(self) -> None:
        f = _make_finding()
        assert dedup_exact([f]) == [f]


class TestDedupMovedCode:
    def test_removes_moved_code(self) -> None:
        f1 = _make_finding(file_path="old/app.py")
        f2 = _make_finding(file_path="new/app.py")
        result = dedup_moved_code([f1, f2])
        assert len(result) == 1
        assert result[0].file_path == "old/app.py"  # Keeps first

    def test_keeps_different_issues_same_file(self) -> None:
        f1 = _make_finding(title="SQL injection", rule_id="SEC001")
        f2 = _make_finding(title="XSS vulnerability", rule_id="SEC002")
        result = dedup_moved_code([f1, f2])
        assert len(result) == 2


class TestDedupSemantic:
    def test_removes_similar_embeddings(self) -> None:
        f1 = _make_finding(title="Issue A")
        f2 = _make_finding(title="Issue B")
        # Nearly identical embeddings
        embeddings = {
            f1.id: [1.0, 0.0, 0.0],
            f2.id: [0.99, 0.01, 0.0],
        }
        result = dedup_semantic([f1, f2], embeddings, threshold=0.9)
        assert len(result) == 1

    def test_keeps_different_embeddings(self) -> None:
        f1 = _make_finding(title="Issue A")
        f2 = _make_finding(title="Issue B")
        # Very different embeddings
        embeddings = {
            f1.id: [1.0, 0.0, 0.0],
            f2.id: [0.0, 1.0, 0.0],
        }
        result = dedup_semantic([f1, f2], embeddings, threshold=0.9)
        assert len(result) == 2

    def test_no_embeddings_returns_all(self) -> None:
        f1 = _make_finding()
        f2 = _make_finding(title="Other")
        result = dedup_semantic([f1, f2], None)
        assert len(result) == 2

    def test_missing_embedding_keeps_finding(self) -> None:
        f1 = _make_finding(title="Issue A")
        f2 = _make_finding(title="Issue B")
        embeddings = {f1.id: [1.0, 0.0, 0.0]}  # f2 has no embedding
        result = dedup_semantic([f1, f2], embeddings, threshold=0.9)
        assert len(result) == 2


class TestCosineSimilarity:
    def test_identical_vectors(self) -> None:
        assert _cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)

    def test_orthogonal_vectors(self) -> None:
        assert _cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)

    def test_opposite_vectors(self) -> None:
        assert _cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)

    def test_zero_vector(self) -> None:
        assert _cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0


class TestDeduplicatePipeline:
    def test_full_pipeline(self) -> None:
        f1 = _make_finding()
        f2 = _make_finding()  # Exact dup
        f3 = _make_finding(file_path="other.py")  # Moved code
        f4 = _make_finding(rule_id="QUA001", title="Different issue")
        result = deduplicate([f1, f2, f3, f4])
        assert len(result) == 2  # f1 (or f2) + f4

    def test_empty_input(self) -> None:
        assert deduplicate([]) == []

    def test_idempotent(self) -> None:
        findings = [
            _make_finding(rule_id="SEC001"),
            _make_finding(rule_id="SEC002"),
            _make_finding(rule_id="SEC001"),  # dup
        ]
        once = deduplicate(findings)
        twice = deduplicate(once)
        assert len(once) == len(twice)
        assert [f.id for f in once] == [f.id for f in twice]
