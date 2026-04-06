"""Tests for the PromptBuilder module."""

from __future__ import annotations

import pytest

from verdis.engine.prompts import DEFAULT_ANALYSIS_TEMPLATE, DEFAULT_SYSTEM_PROMPT, PromptBuilder
from verdis.search.models import SearchResult


class TestPromptBuilderInit:
    """Test PromptBuilder initialization."""

    def test_init_without_template_dir(self):
        """Initialize PromptBuilder without template directory."""
        builder = PromptBuilder()
        assert builder.max_context_tokens == 4096
        assert builder.template_dir is None

    def test_init_with_custom_token_limit(self):
        """Initialize with custom token limit."""
        builder = PromptBuilder(max_context_tokens=2048)
        assert builder.max_context_tokens == 2048

    def test_init_creates_jinja_env(self):
        """Verify Jinja2 environment is created."""
        builder = PromptBuilder()
        assert builder.jinja_env is not None


class TestTemplateLoading:
    """Test template loading functionality."""

    def test_load_template_from_string(self):
        """Load template from string."""
        builder = PromptBuilder()
        template_str = "Hello {{ name }}!"
        template = builder.load_template_from_string(template_str)
        result = template.render(name="World")
        assert result == "Hello World!"

    def test_load_template_from_file(self, tmp_path):
        """Load template from file."""
        template_path = tmp_path / "test.j2"
        template_path.write_text("Greeting: {{ greeting }}")

        builder = PromptBuilder(template_dir=tmp_path)
        template = builder.load_template(template_path)
        result = template.render(greeting="Hello")
        assert result == "Greeting: Hello"

    def test_load_template_file_not_found(self):
        """Raise FileNotFoundError for missing template."""
        builder = PromptBuilder()
        with pytest.raises(FileNotFoundError):
            builder.load_template("/nonexistent/template.j2")


class TestPromptBuilding:
    """Test prompt building with code and context."""

    def test_build_basic_prompt(self):
        """Build basic analysis prompt."""
        builder = PromptBuilder()
        code = "def hello():\n    pass"
        prompt = builder.build_analysis_prompt(
            code=code,
            file_path="test.py",
            language="python",
        )
        assert "test.py" in prompt
        assert "python" in prompt
        assert "def hello():" in prompt

    def test_build_prompt_includes_file_path(self):
        """Prompt includes file path in output."""
        builder = PromptBuilder()
        code = "x = 1"
        prompt = builder.build_analysis_prompt(
            code=code,
            file_path="src/main.py",
            language="python",
        )
        assert "src/main.py" in prompt

    def test_build_prompt_includes_language(self):
        """Prompt includes language identifier."""
        builder = PromptBuilder()
        code = "package main"
        prompt = builder.build_analysis_prompt(
            code=code,
            file_path="main.go",
            language="go",
        )
        assert "go" in prompt.lower()

    def test_build_prompt_with_custom_template(self):
        """Build prompt with custom template."""
        builder = PromptBuilder()
        custom_template = "File: {{ file_path }}\nCode: {{ code_snippet }}"
        prompt = builder.build_analysis_prompt(
            code="test",
            file_path="f.py",
            language="python",
            template=custom_template,
        )
        assert "File: f.py" in prompt
        assert "Code: test" in prompt

    def test_build_prompt_with_project_context(self):
        """Include project context in prompt."""
        builder = PromptBuilder()
        context = "Project uses asyncio for async operations"
        prompt = builder.build_analysis_prompt(
            code="async def main(): pass",
            file_path="async.py",
            language="python",
            project_context=context,
        )
        assert context in prompt

    def test_build_prompt_includes_line_count(self):
        """Prompt includes line count."""
        builder = PromptBuilder()
        code = "line1\nline2\nline3"
        prompt = builder.build_analysis_prompt(
            code=code,
            file_path="test.py",
            language="python",
        )
        # 3 lines
        assert "3" in prompt

    def test_build_prompt_with_max_findings_parameter(self):
        """Include max_findings in template rendering."""
        builder = PromptBuilder()
        code = "x = 1"
        template = "Max findings: {{ max_findings }}"
        prompt = builder.build_analysis_prompt(
            code=code,
            file_path="test.py",
            language="python",
            template=template,
            max_findings=10,
        )
        assert "Max findings: 10" in prompt


class TestSearchContextFormatting:
    """Test formatting of search context results."""

    def test_format_search_context_empty(self):
        """Empty search results produce empty context."""
        builder = PromptBuilder()
        formatted = builder._format_search_context([])
        assert formatted == ""

    def test_format_search_context_single_result(self):
        """Format single search result."""
        builder = PromptBuilder()
        result = SearchResult(
            file_path="utils.py",
            start_line=10,
            end_line=20,
            content="def helper():\n    pass",
            score=0.95,
            source="bm25",
        )
        formatted = builder._format_search_context([result])
        assert "utils.py" in formatted
        assert "10-20" in formatted
        assert "def helper():" in formatted

    def test_format_search_context_multiple_results(self):
        """Format multiple search results grouped by file."""
        builder = PromptBuilder()
        results = [
            SearchResult(
                file_path="a.py",
                start_line=1,
                end_line=5,
                content="code1",
                score=0.9,
                source="bm25",
            ),
            SearchResult(
                file_path="a.py",
                start_line=10,
                end_line=15,
                content="code2",
                score=0.85,
                source="vector",
            ),
            SearchResult(
                file_path="b.py",
                start_line=20,
                end_line=25,
                content="code3",
                score=0.8,
                source="bm25",
            ),
        ]
        formatted = builder._format_search_context(results)
        # Should group by file
        assert formatted.count("**File**:") == 2
        assert "a.py" in formatted
        assert "b.py" in formatted

    def test_search_context_with_prompt(self):
        """Search context appears in final prompt."""
        builder = PromptBuilder()
        code = "import utils"
        results = [
            SearchResult(
                file_path="utils.py",
                start_line=1,
                end_line=3,
                content="related code",
                score=0.9,
                source="bm25",
            ),
        ]
        prompt = builder.build_analysis_prompt(
            code=code,
            file_path="main.py",
            language="python",
            search_context=results,
        )
        assert "utils.py" in prompt
        assert "related code" in prompt


class TestTokenEstimation:
    """Test token estimation functionality."""

    def test_estimate_tokens_empty_string(self):
        """Empty string has 0 tokens."""
        builder = PromptBuilder()
        assert builder.estimate_tokens("") == 0

    def test_estimate_tokens_basic(self):
        """Estimate tokens for simple text."""
        builder = PromptBuilder()
        # Heuristic: ~3 chars per token (conservative for code)
        text = "a" * 100  # 100 chars = ~34 tokens (ceiling of 100/3)
        tokens = builder.estimate_tokens(text)
        assert tokens == 34

    def test_estimate_tokens_code(self):
        """Estimate tokens for code snippet."""
        builder = PromptBuilder()
        code = "def hello():\n    pass\n"
        tokens = builder.estimate_tokens(code)
        # len("def hello():\n    pass\n") = 21 chars / 3 = 7 tokens (rounded up)
        assert tokens >= 7

    def test_estimate_tokens_consistent(self):
        """Token estimation is consistent."""
        builder = PromptBuilder()
        text = "test code content"
        assert builder.estimate_tokens(text) == builder.estimate_tokens(text)


class TestTruncation:
    """Test context truncation to token limits."""

    def test_truncate_text_within_limit(self):
        """Text within limit is not truncated."""
        builder = PromptBuilder()
        text = "short text"
        truncated = builder._truncate_to_token_limit(text, 1000)
        assert truncated == text

    def test_truncate_text_exceeds_limit(self):
        """Text exceeding limit is truncated."""
        builder = PromptBuilder()
        text = "x" * 10000  # Much larger than limit
        truncated = builder._truncate_to_token_limit(text, 100)
        assert len(truncated) < len(text)
        assert "[... truncated ...]" in truncated

    def test_truncate_at_line_boundary(self):
        """Truncation attempts to preserve line boundaries."""
        builder = PromptBuilder()
        text = "line1\nline2\nline3\nline4\nline5"
        truncated = builder._truncate_to_token_limit(text, 10)
        # Should end with newline or truncation marker
        assert "\n" in truncated or "[... truncated ...]" in truncated

    def test_truncate_empty_string(self):
        """Empty string returns empty string."""
        builder = PromptBuilder()
        assert builder._truncate_to_token_limit("", 100) == ""

    def test_build_prompt_truncates_long_code(self):
        """Very long code is truncated in final prompt."""
        builder = PromptBuilder(max_context_tokens=500)
        code = "x = 1\n" * 500  # Very long code
        prompt = builder.build_analysis_prompt(
            code=code,
            file_path="big.py",
            language="python",
        )
        # Prompt should be shorter than if all code was included
        assert len(prompt) < len(code)


class TestDefaultPromptContent:
    """Test that default prompts have expected content."""

    def test_default_system_prompt_exists(self):
        """DEFAULT_SYSTEM_PROMPT contains expected content."""
        assert "senior code reviewer" in DEFAULT_SYSTEM_PROMPT
        assert "security" in DEFAULT_SYSTEM_PROMPT.lower()
        assert "performance" in DEFAULT_SYSTEM_PROMPT.lower()

    def test_default_analysis_template_exists(self):
        """DEFAULT_ANALYSIS_TEMPLATE contains required placeholders."""
        assert "{{ file_path }}" in DEFAULT_ANALYSIS_TEMPLATE
        assert "{{ language }}" in DEFAULT_ANALYSIS_TEMPLATE
        assert "{{ code_snippet }}" in DEFAULT_ANALYSIS_TEMPLATE
        assert "json" in DEFAULT_ANALYSIS_TEMPLATE.lower()

    def test_uses_default_template_when_none_provided(self):
        """Uses DEFAULT_ANALYSIS_TEMPLATE when no template given."""
        builder = PromptBuilder()
        code = "def test(): pass"
        prompt = builder.build_analysis_prompt(
            code=code,
            file_path="test.py",
            language="python",
            template=None,
        )
        # Default template should render JSON output format
        assert "json" in prompt.lower()
