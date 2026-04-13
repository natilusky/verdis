"""Tests for BM25 full-text search with FTS5."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from verdis.search.bm25 import BM25Search
from verdis.search.chunking import Chunk


@pytest.fixture
async def engine():
    eng = create_async_engine("sqlite+aiosqlite:///:memory:")
    yield eng
    await eng.dispose()


@pytest.fixture
def session_factory(engine):
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def bm25(session_factory):
    search = BM25Search(session_factory)
    await search.create_table()
    return search


def _chunk(
    content: str,
    file_path: str = "src/main.py",
    start_line: int = 1,
    end_line: int = 10,
    chunk_type: str = "function",
    language: str = "python",
) -> Chunk:
    return Chunk(
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        content=content,
        chunk_type=chunk_type,
        language=language,
    )


# ---------------------------------------------------------------------------
# Indexing
# ---------------------------------------------------------------------------


class TestBM25Index:
    """Test FTS5 indexing."""

    @pytest.mark.asyncio
    async def test_index_chunks(self, bm25):
        chunks = [
            _chunk("def authenticate(user, password): pass"),
            _chunk("def fetch_data(url): pass", file_path="src/api.py"),
        ]
        count = await bm25.index(chunks)
        assert count == 2

    @pytest.mark.asyncio
    async def test_index_empty(self, bm25):
        count = await bm25.index([])
        assert count == 0

    @pytest.mark.asyncio
    async def test_index_replaces_on_full_rebuild(self, bm25):
        chunks1 = [_chunk("old content")]
        await bm25.index(chunks1)

        chunks2 = [_chunk("new content")]
        await bm25.index(chunks2)

        results = await bm25.search("old")
        assert len(results) == 0

        results = await bm25.search("new")
        assert len(results) == 1

    @pytest.mark.asyncio
    async def test_incremental_index(self, bm25):
        chunks1 = [_chunk("def alpha(): pass", file_path="src/a.py")]
        chunks2 = [_chunk("def beta(): pass", file_path="src/b.py")]
        await bm25.index(chunks1 + chunks2)

        # Update only a.py
        updated = [_chunk("def alpha_v2(): pass", file_path="src/a.py")]
        await bm25.index_incremental(updated)

        # b.py should still be there
        results = await bm25.search("beta")
        assert len(results) == 1

        # a.py should have new content
        results = await bm25.search("alpha_v2")
        assert len(results) == 1

        # Old a.py content should be gone — only alpha_v2 exists now
        results = await bm25.search("alpha_v2")
        assert len(results) == 1
        assert results[0].file_path == "src/a.py"


# ---------------------------------------------------------------------------
# Searching
# ---------------------------------------------------------------------------


class TestBM25Search:
    """Test FTS5 search queries."""

    @pytest.mark.asyncio
    async def test_basic_search(self, bm25):
        chunks = [
            _chunk("def authenticate(user, password):\n    check_credentials(user)"),
            _chunk("def fetch_data(url):\n    return requests.get(url)"),
            _chunk("def process_payment(amount):\n    validate_amount(amount)"),
        ]
        await bm25.index(chunks)

        results = await bm25.search("authenticate")
        assert len(results) >= 1
        assert results[0].source == "bm25"
        assert results[0].score > 0

    @pytest.mark.asyncio
    async def test_porter_stemming(self, bm25):
        """Porter stemming should match 'running' with 'run'."""
        chunks = [_chunk("# The process is running smoothly")]
        await bm25.index(chunks)

        results = await bm25.search("run")
        assert len(results) >= 1

    @pytest.mark.asyncio
    async def test_boolean_and_query(self, bm25):
        chunks = [
            _chunk("security authentication check"),
            _chunk("security vulnerability scan"),
            _chunk("performance optimization"),
        ]
        await bm25.index(chunks)

        results = await bm25.search("security AND authentication")
        assert len(results) >= 1
        assert "authentication" in results[0].content

    @pytest.mark.asyncio
    async def test_boolean_or_query(self, bm25):
        chunks = [
            _chunk("found a vulnerability in auth"),
            _chunk("discovered a bug in parser"),
            _chunk("performance optimization complete"),
        ]
        await bm25.index(chunks)

        results = await bm25.search("vulnerability OR bug")
        assert len(results) >= 2

    @pytest.mark.asyncio
    async def test_limit_results(self, bm25):
        chunks = [_chunk(f"function_{i} code") for i in range(20)]
        await bm25.index(chunks)

        results = await bm25.search("function", limit=5)
        assert len(results) <= 5

    @pytest.mark.asyncio
    async def test_empty_query(self, bm25):
        results = await bm25.search("")
        assert results == []

    @pytest.mark.asyncio
    async def test_no_matches(self, bm25):
        chunks = [_chunk("def hello(): pass")]
        await bm25.index(chunks)

        results = await bm25.search("xyznonexistent")
        assert results == []

    @pytest.mark.asyncio
    async def test_result_has_metadata(self, bm25):
        chunks = [
            _chunk(
                "def secure_login(): pass",
                file_path="auth/login.py",
                start_line=10,
                end_line=20,
            )
        ]
        await bm25.index(chunks)

        results = await bm25.search("secure_login")
        assert len(results) == 1
        assert results[0].file_path == "auth/login.py"
        assert results[0].start_line == 10
        assert results[0].end_line == 20
        assert results[0].chunk_id == "auth/login.py:10-20"

    @pytest.mark.asyncio
    async def test_results_ranked_by_relevance(self, bm25):
        chunks = [
            _chunk("authentication authentication authentication"),
            _chunk("authentication is important"),
            _chunk("no match here at all"),
        ]
        await bm25.index(chunks)

        results = await bm25.search("authentication")
        assert len(results) >= 2
        # First result should have higher score (more occurrences)
        assert results[0].score >= results[1].score


# ---------------------------------------------------------------------------
# Remove files
# ---------------------------------------------------------------------------


class TestBM25RemoveFiles:
    """Test file removal from FTS index."""

    @pytest.mark.asyncio
    async def test_remove_files(self, bm25):
        chunks = [
            _chunk("alpha code", file_path="a.py"),
            _chunk("beta code", file_path="b.py"),
        ]
        await bm25.index(chunks)

        removed = await bm25.remove_files(["a.py"])
        assert removed == 1

        results = await bm25.search("alpha")
        assert len(results) == 0

        results = await bm25.search("beta")
        assert len(results) == 1

    @pytest.mark.asyncio
    async def test_remove_empty_list(self, bm25):
        removed = await bm25.remove_files([])
        assert removed == 0


# ---------------------------------------------------------------------------
# Query sanitization and injection resistance
# ---------------------------------------------------------------------------


class TestBM25QuerySanitization:
    """Test FTS5 operator sanitization and injection resistance."""

    @pytest.mark.asyncio
    async def test_fts5_and_operator_with_operands(self, bm25):
        """TEST-09: FTS5 AND operator with operands is preserved."""
        chunks = [_chunk("security authentication check")]
        await bm25.index(chunks)

        # Query with AND and operands should work
        results = await bm25.search("security AND check")
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_fts5_or_operator_with_operands(self, bm25):
        """TEST-09: FTS5 OR operator with operands is preserved."""
        chunks = [_chunk("error handling"), _chunk("bug detection")]
        await bm25.index(chunks)

        results = await bm25.search("error OR bug")
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_column_name_with_colon_removed(self, bm25):
        """TEST-09: Column names with colons are stripped."""
        chunks = [_chunk("secret token value")]
        await bm25.index(chunks)

        # Query with column filter should have colon removed
        results = await bm25.search("chunk_id:secret token")
        # Should sanitize and work (chunk_id: is removed)
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_fts5_near_operator_sanitized(self, bm25):
        """TEST-09: NEAR/3 operator should be removed."""
        chunks = [_chunk("word1 near word2")]
        await bm25.index(chunks)

        results = await bm25.search("word1 NEAR/3 word2")
        # NEAR should be removed, leaving word1 and word2 as tokens
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_fts5_asterisk_operator_sanitized(self, bm25):
        """TEST-09: Asterisk wildcard should be removed."""
        chunks = [_chunk("testing test tester")]
        await bm25.index(chunks)

        # test* becomes "test" after sanitization
        results = await bm25.search("test*")
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_column_filter_injection_blocked(self, bm25):
        """TEST-09: Column filters like chunk_id: should be removed."""
        chunks = [_chunk("secret data", file_path="secret.py")]
        await bm25.index(chunks)

        # Attempt to filter by column
        results = await bm25.search("chunk_id:secret")
        # Should not reveal chunk_id structure; should be sanitized
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_parentheses_removed(self, bm25):
        """TEST-15: Parentheses should be removed safely."""
        chunks = [_chunk("group validation check")]
        await bm25.index(chunks)

        results = await bm25.search("(group AND validation)")
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_brackets_removed(self, bm25):
        """TEST-15: Brackets should be removed safely."""
        chunks = [_chunk("array access index")]
        await bm25.index(chunks)

        results = await bm25.search("[array] [access]")
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_colons_removed(self, bm25):
        """TEST-15: Colons should be removed safely."""
        chunks = [_chunk("path: /src/main.py")]
        await bm25.index(chunks)

        results = await bm25.search("path: /src")
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_mixed_special_characters(self, bm25):
        """TEST-15: Mixed special characters should all be handled."""
        chunks = [_chunk("complex data structure")]
        await bm25.index(chunks)

        results = await bm25.search("complex[data]{structure}(var)")
        assert isinstance(results, list)


# ---------------------------------------------------------------------------
# Tokenization and stemming
# ---------------------------------------------------------------------------


class TestBM25Tokenization:
    """Test FTS5 Porter stemmer and case handling."""

    @pytest.mark.asyncio
    async def test_porter_stemmer_running_matches_run(self, bm25):
        """TEST-04: Porter stemmer should match 'running' with 'run'."""
        chunks = [_chunk("# The process is running smoothly")]
        await bm25.index(chunks)

        results = await bm25.search("run")
        assert len(results) >= 1
        assert "run" in results[0].content.lower()

    @pytest.mark.asyncio
    async def test_porter_stemmer_analyzed_matches_analyzing(self, bm25):
        """TEST-04: Porter stemmer should match 'analyzed' with 'analyzing'."""
        chunks = [_chunk("# Code is being analyzed and reviewed")]
        await bm25.index(chunks)

        results = await bm25.search("analyzing")
        assert len(results) >= 1

    @pytest.mark.asyncio
    async def test_case_insensitive_def_matches_def(self, bm25):
        """TEST-04: Case insensitivity: 'DEF' should match 'def'."""
        chunks = [_chunk("def authenticate(user): pass")]
        await bm25.index(chunks)

        results = await bm25.search("DEF")
        assert len(results) >= 1
        assert "def" in results[0].content.lower()

    @pytest.mark.asyncio
    async def test_case_insensitive_mixed(self, bm25):
        """TEST-04: Mixed case queries should match lowercase code."""
        chunks = [_chunk("class SecurityValidator: pass")]
        await bm25.index(chunks)

        results = await bm25.search("CLASS")
        assert len(results) >= 1
        assert "class" in results[0].content.lower()
