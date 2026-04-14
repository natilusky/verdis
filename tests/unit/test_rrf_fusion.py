"""Tests for Reciprocal Rank Fusion algorithm."""

from __future__ import annotations

import pytest

from verdis.search.fusion import DEFAULT_RRF_K, RRFFusion
from verdis.search.models import SearchResult


def _result(
    chunk_id: str,
    score: float = 1.0,
    source: str = "bm25",
    file_path: str = "src/main.py",
) -> SearchResult:
    return SearchResult(
        file_path=file_path,
        start_line=1,
        end_line=10,
        content=f"content for {chunk_id}",
        score=score,
        source=source,
        chunk_id=chunk_id,
    )


# ---------------------------------------------------------------------------
# Core RRF algorithm
# ---------------------------------------------------------------------------


class TestRRFScoreCalculation:
    """Test RRF score computation with known inputs."""

    def test_single_result_both_lists(self):
        """Document at rank 1 in both lists gets highest score."""
        fusion = RRFFusion(k=60)
        bm25 = [_result("A", source="bm25")]
        vector = [_result("A", source="vector")]
        fused = fusion.fuse(bm25, vector)

        assert len(fused) == 1
        expected_score = 1 / (60 + 1) + 1 / (60 + 1)
        assert fused[0].score == pytest.approx(expected_score)
        assert fused[0].source == "fused"

    def test_rank_ordering_matters(self):
        """Document appearing high in both lists beats one high in only one."""
        fusion = RRFFusion(k=60)
        # B: rank 1 in BM25, rank 1 in vector → 1/61 + 1/61 (best)
        # A: rank 2 in BM25, rank 5 in vector → 1/62 + 1/65
        bm25 = [_result("B"), _result("A"), _result("C")]
        vector = [_result("B"), _result("D"), _result("E"), _result("F"), _result("A")]
        fused = fusion.fuse(bm25, vector)

        # B at rank 1+1 should be first
        assert fused[0].chunk_id == "B"

    def test_document_in_one_list_only(self):
        """Documents appearing in only one list get a penalty rank."""
        fusion = RRFFusion(k=60)
        bm25 = [_result("A")]
        vector = [_result("B")]
        fused = fusion.fuse(bm25, vector)

        assert len(fused) == 2
        # Both should have the same score since each is rank 1 in one
        # list and penalty rank (2) in the other
        assert fused[0].score == pytest.approx(fused[1].score)

    def test_known_score_values(self):
        """Verify exact RRF scores with k=60."""
        fusion = RRFFusion(k=60)
        # A: rank 1 in BM25, rank 2 in vector
        # B: rank 2 in BM25, rank 1 in vector
        bm25 = [_result("A"), _result("B")]
        vector = [_result("B"), _result("A")]
        fused = fusion.fuse(bm25, vector)

        # Both should have equal scores: 1/(60+1) + 1/(60+2) = 1/61 + 1/62
        expected = 1 / 61 + 1 / 62
        for r in fused:
            assert r.score == pytest.approx(expected)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


class TestRRFEdgeCases:
    """Test fusion edge cases."""

    def test_empty_bm25_results(self):
        fusion = RRFFusion(k=60)
        vector = [_result("A", source="vector"), _result("B", source="vector")]
        fused = fusion.fuse([], vector)
        assert len(fused) == 2

    def test_empty_vector_results(self):
        fusion = RRFFusion(k=60)
        bm25 = [_result("A"), _result("B")]
        fused = fusion.fuse(bm25, [])
        assert len(fused) == 2

    def test_both_empty(self):
        fusion = RRFFusion(k=60)
        fused = fusion.fuse([], [])
        assert fused == []

    def test_single_result(self):
        fusion = RRFFusion(k=60)
        bm25 = [_result("A")]
        fused = fusion.fuse(bm25, [])
        assert len(fused) == 1
        assert fused[0].chunk_id == "A"

    def test_completely_disjoint_sets(self):
        fusion = RRFFusion(k=60)
        bm25 = [_result("A"), _result("B")]
        vector = [_result("C"), _result("D")]
        fused = fusion.fuse(bm25, vector)
        assert len(fused) == 4
        chunk_ids = {r.chunk_id for r in fused}
        assert chunk_ids == {"A", "B", "C", "D"}

    def test_limit_truncates_results(self):
        fusion = RRFFusion(k=60)
        bm25 = [_result(f"r{i}") for i in range(20)]
        fused = fusion.fuse(bm25, [], limit=5)
        assert len(fused) == 5


# ---------------------------------------------------------------------------
# Weight configuration
# ---------------------------------------------------------------------------


class TestRRFWeights:
    """Test fusion weight configuration."""

    def test_bm25_weight_boost(self):
        """Higher BM25 weight should favor BM25-ranked documents."""
        fusion = RRFFusion(k=60, bm25_weight=2.0, vector_weight=1.0)
        # A: rank 1 in BM25, not in vector
        # B: not in BM25, rank 1 in vector
        bm25 = [_result("A")]
        vector = [_result("B")]
        fused = fusion.fuse(bm25, vector)

        # A should rank higher due to BM25 weight boost
        assert fused[0].chunk_id == "A"

    def test_vector_weight_boost(self):
        """Higher vector weight should favor vector-ranked documents."""
        fusion = RRFFusion(k=60, bm25_weight=1.0, vector_weight=2.0)
        bm25 = [_result("A")]
        vector = [_result("B")]
        fused = fusion.fuse(bm25, vector)

        assert fused[0].chunk_id == "B"

    def test_equal_weights_symmetric(self):
        """Equal weights should produce symmetric results for swapped lists."""
        fusion = RRFFusion(k=60, bm25_weight=1.0, vector_weight=1.0)
        results_a = fusion.fuse([_result("X")], [_result("Y")])
        results_b = fusion.fuse([_result("Y")], [_result("X")])

        # Both should have equal scores (just swapped positions)
        assert results_a[0].score == pytest.approx(results_b[0].score)

    def test_default_k_value(self):
        fusion = RRFFusion()
        assert fusion.k == DEFAULT_RRF_K

    def test_invalid_k_raises(self):
        with pytest.raises(ValueError, match="k must be"):
            RRFFusion(k=0)


# ---------------------------------------------------------------------------
# Metadata preservation
# ---------------------------------------------------------------------------


class TestRRFMetadata:
    """Test that fused results preserve chunk metadata."""

    def test_preserves_file_path(self):
        fusion = RRFFusion(k=60)
        bm25 = [
            SearchResult(
                file_path="auth/login.py",
                start_line=10,
                end_line=25,
                content="def login(): pass",
                score=5.0,
                source="bm25",
                chunk_id="auth/login.py:10-25",
            )
        ]
        fused = fusion.fuse(bm25, [])
        assert fused[0].file_path == "auth/login.py"
        assert fused[0].start_line == 10
        assert fused[0].end_line == 25
        assert fused[0].content == "def login(): pass"
        assert fused[0].chunk_id == "auth/login.py:10-25"


# ---------------------------------------------------------------------------
# Invariant and property-based tests
# ---------------------------------------------------------------------------


class TestRRFInvariants:
    """Test RRF invariants and properties."""

    def test_all_fused_scores_positive(self):
        """TEST-06: All fused RRF scores should be positive."""
        fusion = RRFFusion(k=60)
        bm25 = [_result(f"a{i}") for i in range(5)]
        vector = [_result(f"v{i}") for i in range(5)]
        fused = fusion.fuse(bm25, vector)

        for result in fused:
            assert result.score > 0, "All RRF scores must be positive"

    def test_result_count_respects_limit(self):
        """TEST-06: Result count should never exceed limit."""
        fusion = RRFFusion(k=60)
        bm25 = [_result(f"r{i}") for i in range(50)]
        vector = [_result(f"s{i}") for i in range(50)]

        for limit in [1, 5, 10, 20]:
            fused = fusion.fuse(bm25, vector, limit=limit)
            assert len(fused) <= limit

    def test_result_count_bounded_by_unique_items(self):
        """TEST-06: Result count <= min(limit, total unique chunks)."""
        fusion = RRFFusion(k=60)
        bm25 = [_result("a"), _result("b"), _result("c")]
        vector = [_result("x"), _result("y")]
        # Total unique: 5 items (a, b, c, x, y)
        fused = fusion.fuse(bm25, vector, limit=10)
        assert len(fused) <= 5

    def test_ordering_is_descending_by_score(self):
        """TEST-06: Results should be ordered by score descending."""
        fusion = RRFFusion(k=60)
        # Create results with predictable scores
        bm25 = [_result("high"), _result("low")]
        vector = [_result("high")]  # high appears in both, low in one
        fused = fusion.fuse(bm25, vector)

        # "high" should have higher score than "low"
        high_result = [r for r in fused if r.chunk_id == "high"][0]
        low_result = [r for r in fused if r.chunk_id == "low"][0]
        assert high_result.score > low_result.score

    def test_scores_are_monotone_descending(self):
        """TEST-06: Scores should monotonically decrease."""
        fusion = RRFFusion(k=60)
        bm25 = [_result(f"r{i}") for i in range(20)]
        vector = [_result(f"r{i}") for i in range(20)]
        fused = fusion.fuse(bm25, vector, limit=10)

        scores = [r.score for r in fused]
        for i in range(len(scores) - 1):
            assert scores[i] >= scores[i + 1]


# ---------------------------------------------------------------------------
# Edge cases: limit and empty results
# ---------------------------------------------------------------------------


class TestRRFLimitAndEmpty:
    """Test limit parameter and empty result edge cases."""

    def test_limit_zero_returns_empty(self):
        """TEST-12: limit=0 should return empty list."""
        fusion = RRFFusion(k=60)
        bm25 = [_result("a"), _result("b")]
        fused = fusion.fuse(bm25, [], limit=0)
        assert fused == []

    def test_limit_one_returns_single_result(self):
        """TEST-12: limit=1 should return at most one result."""
        fusion = RRFFusion(k=60)
        bm25 = [_result("a"), _result("b"), _result("c")]
        fused = fusion.fuse(bm25, [], limit=1)
        assert len(fused) == 1
        assert fused[0].chunk_id == "a"

    def test_limit_larger_than_results(self):
        """TEST-12: If limit > available results, return all results."""
        fusion = RRFFusion(k=60)
        bm25 = [_result("a"), _result("b")]
        vector = [_result("c")]
        fused = fusion.fuse(bm25, vector, limit=100)
        assert len(fused) == 3


# ---------------------------------------------------------------------------
# Duplicate content with different chunk_ids
# ---------------------------------------------------------------------------


class TestRRFDuplicateContent:
    """Test RRF handling of duplicate content with different IDs."""

    def test_same_content_different_chunk_ids(self):
        """TEST-13: Same content with different chunk_ids."""
        fusion = RRFFusion(k=60)
        # Two results with identical content but different chunk_ids
        bm25 = [
            SearchResult(
                file_path="src/a.py",
                start_line=1,
                end_line=10,
                content="def foo(): pass",
                score=1.0,
                source="bm25",
                chunk_id="src/a.py:1-10",
            ),
            SearchResult(
                file_path="src/b.py",
                start_line=1,
                end_line=10,
                content="def foo(): pass",
                score=0.9,
                source="bm25",
                chunk_id="src/b.py:1-10",
            ),
        ]
        fused = fusion.fuse(bm25, [])
        # Both should be in results (different chunk_ids)
        assert len(fused) == 2

    def test_duplicate_chunk_ids_use_first_occurrence(self):
        """TEST-13: Duplicate chunk_ids use first result."""
        fusion = RRFFusion(k=60)
        bm25 = [
            _result("dup", file_path="src/a.py"),
            _result("dup", file_path="src/b.py"),  # Same chunk_id
        ]
        # Both have same chunk_id, only first should be used
        fused = fusion.fuse(bm25, [])
        assert len(fused) == 1


# ---------------------------------------------------------------------------
# Large result sets
# ---------------------------------------------------------------------------


class TestRRFLargeResults:
    """Test RRF with large result sets."""

    def test_large_result_set_100_items(self):
        """TEST-17: Handle 100+ items correctly."""
        fusion = RRFFusion(k=60)
        bm25 = [_result(f"bm25_{i}") for i in range(100)]
        vector = [_result(f"vec_{i}") for i in range(100)]
        fused = fusion.fuse(bm25, vector, limit=50)
        assert len(fused) == 50

    def test_large_disjoint_sets(self):
        """TEST-17: Large disjoint sets handle correctly."""
        fusion = RRFFusion(k=60)
        bm25 = [_result(f"bm25_{i}") for i in range(150)]
        vector = [_result(f"vec_{i}") for i in range(150)]
        fused = fusion.fuse(bm25, vector, limit=100)
        assert len(fused) == 100

    def test_score_ordering_with_many_results(self):
        """TEST-17: Large sets maintain score ordering."""
        fusion = RRFFusion(k=60)
        bm25 = [_result(f"r{i}") for i in range(80)]
        vector = [_result(f"r{i}") for i in range(80)]
        fused = fusion.fuse(bm25, vector, limit=50)

        scores = [r.score for r in fused]
        # Verify strictly descending (or equal for ties)
        for i in range(len(scores) - 1):
            assert scores[i] >= scores[i + 1]
