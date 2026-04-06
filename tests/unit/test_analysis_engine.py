"""Tests for the AnalysisEngine module."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from verdis.engine.analyzer import AnalysisEngine, AnalysisReport, AnalysisResult
from verdis.llm.ollama_client import GenerateResponse
from verdis.models.finding import Finding


@pytest.fixture
def mock_inference_engine():
    """Create a mocked InferenceEngine."""
    engine = AsyncMock()
    engine.analyze = AsyncMock()
    return engine


@pytest.fixture
def mock_prompt_builder():
    """Create a mocked PromptBuilder."""
    builder = MagicMock()
    builder.build_analysis_prompt = MagicMock(return_value="test prompt")
    return builder


@pytest.fixture
def mock_validator():
    """Create a mocked FindingValidator."""
    validator = MagicMock()
    validator.validate_findings = MagicMock()
    return validator


@pytest.fixture
def sample_analysis_engine(mock_inference_engine, mock_prompt_builder, mock_validator):
    """Create an AnalysisEngine with mocked dependencies."""
    return AnalysisEngine(
        inference_engine=mock_inference_engine,
        prompt_builder=mock_prompt_builder,
        validator=mock_validator,
    )


@pytest.fixture
def sample_code() -> str:
    """Sample Python code for analysis."""
    return """def unsafe_query(user_id):
    query = f"SELECT * FROM users WHERE id = {user_id}"
    return db.execute(query)

def process_file():
    try:
        data = read_file()
    except:
        pass
"""


@pytest.fixture
def sample_findings() -> list[Finding]:
    """Sample findings for testing."""
    return [
        Finding(
            file_path="test.py",
            line_start=1,
            line_end=3,
            severity="CRITICAL",
            confidence="Verified",
            title="SQL injection",
            description="Unsafe query",
            evidence='f"SELECT * FROM users WHERE id = {user_id}"',
            rule_id="SEC001",
        ),
        Finding(
            file_path="test.py",
            line_start=6,
            line_end=8,
            severity="HIGH",
            confidence="Likely",
            title="Bare except",
            description="Too broad exception",
            evidence="except:",
            rule_id="ERR001",
        ),
    ]


class TestAnalysisResultDataclass:
    """Test AnalysisResult dataclass."""

    def test_creates_with_defaults(self):
        """AnalysisResult creates with file_path."""
        result = AnalysisResult(file_path="test.py")
        assert result.file_path == "test.py"
        assert result.findings == []
        assert result.validation_errors == []
        assert result.duration_seconds == 0.0

    def test_stores_findings(self, sample_findings):
        """AnalysisResult stores findings."""
        result = AnalysisResult(
            file_path="test.py",
            findings=sample_findings,
        )
        assert len(result.findings) == 2

    def test_stores_validation_errors(self):
        """AnalysisResult stores validation errors."""
        errors = ["Error 1", "Error 2"]
        result = AnalysisResult(
            file_path="test.py",
            validation_errors=errors,
        )
        assert len(result.validation_errors) == 2

    def test_stores_metrics(self):
        """AnalysisResult stores performance metrics."""
        result = AnalysisResult(
            file_path="test.py",
            tokens_per_second=45.2,
            duration_seconds=2.5,
            model_used="qwen2.5-coder:14b",
        )
        assert result.tokens_per_second == 45.2
        assert result.duration_seconds == 2.5
        assert result.model_used == "qwen2.5-coder:14b"


class TestAnalysisReportDataclass:
    """Test AnalysisReport dataclass."""

    def test_creates_with_defaults(self):
        """AnalysisReport creates with empty defaults."""
        report = AnalysisReport()
        assert report.results == []
        assert report.total_findings == 0
        assert report.total_errors == 0
        assert report.duration_seconds == 0.0

    def test_aggregates_results(self):
        """AnalysisReport aggregates multiple results."""
        results = [
            AnalysisResult(
                file_path="a.py",
                findings=[
                    Finding(
                        file_path="a.py",
                        line_start=1,
                        line_end=1,
                        severity="MEDIUM",
                        confidence="Likely",
                        title="Issue",
                        description="Desc",
                        rule_id="GEN001",
                    )
                ],
            ),
            AnalysisResult(file_path="b.py"),
        ]
        report = AnalysisReport(
            results=results,
            total_findings=1,
            files_analyzed=2,
        )
        assert len(report.results) == 2
        assert report.total_findings == 1


class TestAnalyzeFile:
    """Test single file analysis."""

    @pytest.mark.asyncio
    async def test_analyze_file_returns_analysis_result(
        self,
        sample_analysis_engine,
        sample_code,
        sample_findings,
    ):
        """analyze_file returns AnalysisResult."""
        # Setup mocks
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response='[{"title": "test"}]',
            done=True,
            eval_count=100,
            eval_duration=2000000000,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.return_value = (
            sample_findings,
            [],
        )

        result = await sample_analysis_engine.analyze_file(
            file_path="test.py",
            code=sample_code,
            language="python",
        )

        assert isinstance(result, AnalysisResult)
        assert result.file_path == "test.py"

    @pytest.mark.asyncio
    async def test_analyze_file_populates_findings(
        self,
        sample_analysis_engine,
        sample_code,
        sample_findings,
    ):
        """Findings are populated in result."""
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="[]",
            done=True,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.return_value = (
            sample_findings,
            [],
        )

        result = await sample_analysis_engine.analyze_file(
            file_path="test.py",
            code=sample_code,
            language="python",
        )

        assert len(result.findings) == 2

    @pytest.mark.asyncio
    async def test_analyze_file_captures_model_info(
        self,
        sample_analysis_engine,
        sample_code,
    ):
        """Model info is captured from response."""
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="[]",
            done=True,
            eval_count=200,
            eval_duration=4000000000,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.return_value = ([], [])

        result = await sample_analysis_engine.analyze_file(
            file_path="test.py",
            code=sample_code,
            language="python",
        )

        assert result.model_used == "qwen2.5-coder:14b"
        assert result.tokens_per_second > 0

    @pytest.mark.asyncio
    async def test_analyze_file_handles_llm_timeout(
        self,
        sample_analysis_engine,
        sample_code,
    ):
        """LLM timeout produces error without crashing."""
        sample_analysis_engine.inference_engine.analyze.side_effect = TimeoutError("LLM timeout")

        result = await sample_analysis_engine.analyze_file(
            file_path="test.py",
            code=sample_code,
            language="python",
        )

        assert result.file_path == "test.py"
        assert len(result.validation_errors) > 0
        assert len(result.findings) == 0

    @pytest.mark.asyncio
    async def test_analyze_file_handles_validation_error(
        self,
        sample_analysis_engine,
        sample_code,
    ):
        """Validation errors are captured."""
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="invalid json",
            done=True,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.side_effect = ValueError(
            "Invalid finding"
        )

        result = await sample_analysis_engine.analyze_file(
            file_path="test.py",
            code=sample_code,
            language="python",
        )

        assert len(result.validation_errors) > 0

    @pytest.mark.asyncio
    async def test_analyze_file_with_search_context(
        self,
        sample_analysis_engine,
        sample_code,
        sample_findings,
    ):
        """Search context is retrieved and used."""
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="[]",
            done=True,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.return_value = (
            sample_findings,
            [],
        )
        sample_analysis_engine.search_pipeline = AsyncMock()
        sample_analysis_engine.search_pipeline.search = AsyncMock(return_value=[])

        result = await sample_analysis_engine.analyze_file(
            file_path="test.py",
            code=sample_code,
            language="python",
        )

        assert isinstance(result, AnalysisResult)

    @pytest.mark.asyncio
    async def test_analyze_file_duration_measured(
        self,
        sample_analysis_engine,
        sample_code,
    ):
        """Duration is measured."""
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="[]",
            done=True,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.return_value = ([], [])

        result = await sample_analysis_engine.analyze_file(
            file_path="test.py",
            code=sample_code,
            language="python",
        )

        assert result.duration_seconds >= 0

    @pytest.mark.asyncio
    async def test_analyze_file_builds_prompt(
        self,
        sample_analysis_engine,
        sample_code,
    ):
        """Prompt builder is called."""
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="[]",
            done=True,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.return_value = ([], [])

        await sample_analysis_engine.analyze_file(
            file_path="test.py",
            code=sample_code,
            language="python",
        )

        sample_analysis_engine.prompt_builder.build_analysis_prompt.assert_called_once()
        call_kwargs = sample_analysis_engine.prompt_builder.build_analysis_prompt.call_args[1]
        assert call_kwargs["file_path"] == "test.py"
        assert call_kwargs["language"] == "python"


class TestAnalyzeProject:
    """Test project-level analysis."""

    @pytest.mark.asyncio
    async def test_analyze_project_returns_report(
        self,
        sample_analysis_engine,
        tmp_path,
    ):
        """analyze_project returns AnalysisReport."""
        # Create test files
        src = tmp_path / "src"
        src.mkdir()
        (src / "main.py").write_text("x = 1")

        report = await sample_analysis_engine.analyze_project(tmp_path)
        assert isinstance(report, AnalysisReport)

    @pytest.mark.asyncio
    async def test_analyze_project_handles_no_files(
        self,
        sample_analysis_engine,
        tmp_path,
    ):
        """Empty directory produces empty report."""
        # Create empty directory
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        report = await sample_analysis_engine.analyze_project(empty_dir)
        assert report.files_analyzed == 0
        assert report.total_findings == 0

    @pytest.mark.asyncio
    async def test_analyze_project_measures_duration(
        self,
        sample_analysis_engine,
        tmp_path,
    ):
        """Project analysis measures total duration."""
        src = tmp_path / "src"
        src.mkdir()
        (src / "test.py").write_text("x = 1")

        report = await sample_analysis_engine.analyze_project(tmp_path)
        assert report.duration_seconds >= 0

    @pytest.mark.asyncio
    async def test_analyze_project_respects_max_files(
        self,
        sample_analysis_engine,
        tmp_path,
    ):
        """Project analysis respects max_files limit."""
        src = tmp_path / "src"
        src.mkdir()
        for i in range(5):
            (src / f"file{i}.py").write_text(f"x = {i}")

        report = await sample_analysis_engine.analyze_project(
            tmp_path,
            max_files=2,
        )
        assert report.files_analyzed <= 2


class TestSearchContextRetrieval:
    """Test search context retrieval in analysis."""

    @pytest.mark.asyncio
    async def test_get_search_context_returns_list(
        self,
        sample_analysis_engine,
        sample_code,
    ):
        """_get_search_context returns a list of SearchResult objects."""
        sample_analysis_engine.search_pipeline = AsyncMock()
        sample_analysis_engine.search_pipeline.search = AsyncMock(return_value=[])

        context = await sample_analysis_engine._get_search_context(
            "test.py",
            sample_code,
        )

        assert isinstance(context, list)
        assert context == []

    @pytest.mark.asyncio
    async def test_get_search_context_without_pipeline_returns_empty(
        self,
        sample_analysis_engine,
        sample_code,
    ):
        """Returns empty list when no search pipeline."""
        sample_analysis_engine.search_pipeline = None
        context = await sample_analysis_engine._get_search_context(
            "test.py",
            sample_code,
        )
        assert context == []

    @pytest.mark.asyncio
    async def test_get_search_context_excludes_current_file(
        self,
        sample_analysis_engine,
        sample_code,
    ):
        """Search results for current file are excluded."""
        from verdis.search.models import SearchResult

        result = SearchResult(
            file_path="test.py",  # Same as being analyzed
            start_line=1,
            end_line=5,
            content="code",
            score=0.9,
            source="bm25",
        )
        sample_analysis_engine.search_pipeline = AsyncMock()
        sample_analysis_engine.search_pipeline.search = AsyncMock(return_value=[result])

        context = await sample_analysis_engine._get_search_context(
            "test.py",
            sample_code,
        )

        # Current file should be excluded
        assert all(r.file_path != "test.py" for r in context)


class TestConcurrentAnalysis:
    """Test concurrent multi-file analysis."""

    @pytest.mark.asyncio
    async def test_analyze_project_multiple_files(
        self,
        sample_analysis_engine,
        tmp_path,
    ):
        """analyze_project analyzes multiple files concurrently."""
        # Create 3 test files
        src = tmp_path / "src"
        src.mkdir()
        (src / "file1.py").write_text("x = 1")
        (src / "file2.py").write_text("y = 2")
        (src / "file3.py").write_text("z = 3")

        # Mock the inference engine to return empty findings
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="[]",
            done=True,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.return_value = (
            [],
            [],
        )

        report = await sample_analysis_engine.analyze_project(tmp_path)

        assert report.files_analyzed >= 3
        assert len(report.results) >= 3

    @pytest.mark.asyncio
    async def test_concurrent_analysis_error_isolation(
        self,
        sample_analysis_engine,
        tmp_path,
    ):
        """Failed analysis in one file doesn't block others."""
        # Create 3 test files
        src = tmp_path / "src"
        src.mkdir()
        (src / "file1.py").write_text("x = 1")
        (src / "file2.py").write_text("y = 2")
        (src / "file3.py").write_text("z = 3")

        # Mock: first call raises error, others succeed
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response="[]",
            done=True,
        )
        sample_analysis_engine.inference_engine.analyze.side_effect = [
            TimeoutError("Timeout on file1"),
            response,
            response,
        ]
        sample_analysis_engine.validator.validate_findings.return_value = (
            [],
            [],
        )

        report = await sample_analysis_engine.analyze_project(tmp_path)

        # Should analyze all 3 files despite first one failing
        assert report.files_analyzed >= 3
        # At least one result should have validation errors
        has_errors = any(len(result.validation_errors) > 0 for result in report.results)
        assert has_errors

    @pytest.mark.asyncio
    async def test_findings_accumulated_across_files(
        self,
        sample_analysis_engine,
        sample_findings,
        tmp_path,
    ):
        """Findings from multiple files are aggregated."""
        # Create 2 test files
        src = tmp_path / "src"
        src.mkdir()
        (src / "file1.py").write_text("x = 1")
        (src / "file2.py").write_text("y = 2")

        # Mock responses
        response = GenerateResponse(
            model="qwen2.5-coder:14b",
            response='[{"title": "test"}]',
            done=True,
        )
        sample_analysis_engine.inference_engine.analyze.return_value = response
        sample_analysis_engine.validator.validate_findings.return_value = (
            sample_findings,
            [],
        )

        report = await sample_analysis_engine.analyze_project(tmp_path)

        # Findings should be aggregated from both files
        assert report.total_findings >= len(sample_findings)
        # Each result should have findings
        results_with_findings = [r for r in report.results if len(r.findings) > 0]
        assert len(results_with_findings) >= 2


class TestFindingsPersistence:
    """Test persistence of findings to database."""

    @pytest.mark.asyncio
    async def test_persist_findings_without_store(
        self,
        sample_analysis_engine,
        sample_findings,
    ):
        """No-op if findings_store is None."""
        sample_analysis_engine.findings_store = None
        saved = await sample_analysis_engine._persist_findings(
            "project1",
            "session1",
            sample_findings,
        )
        assert saved == 0

    @pytest.mark.asyncio
    async def test_persist_findings_with_store(
        self,
        sample_analysis_engine,
        sample_findings,
    ):
        """Findings are saved via store."""
        mock_store = AsyncMock()
        mock_store.save_findings = AsyncMock(return_value=2)
        sample_analysis_engine.findings_store = mock_store

        saved = await sample_analysis_engine._persist_findings(
            "project1",
            "session1",
            sample_findings,
        )

        assert saved == 2
        mock_store.save_findings.assert_called_once()

    @pytest.mark.asyncio
    async def test_persist_empty_findings_returns_zero(
        self,
        sample_analysis_engine,
    ):
        """Empty findings list returns 0."""
        sample_analysis_engine.findings_store = AsyncMock()
        saved = await sample_analysis_engine._persist_findings(
            "project1",
            "session1",
            [],
        )
        assert saved == 0
