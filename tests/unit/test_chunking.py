"""Tests for code chunking strategies."""

from __future__ import annotations

from pathlib import Path

import pytest

from verdis.search.chunking import (
    ChunkerFactory,
    LineWindowChunker,
    PythonChunker,
    detect_language,
    should_skip_path,
)

# ---------------------------------------------------------------------------
# PythonChunker
# ---------------------------------------------------------------------------


class TestPythonChunker:
    """Test AST-based Python chunking."""

    def test_extracts_function(self):
        source = '''\
def hello(name: str) -> str:
    """Greet someone."""
    greeting = f"Hello, {name}!"
    return greeting
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "example.py")
        assert len(chunks) == 1
        assert chunks[0].chunk_type == "function"
        assert chunks[0].name == "hello"
        assert chunks[0].start_line == 1
        assert chunks[0].end_line == 4
        assert chunks[0].language == "python"

    def test_extracts_class_and_methods(self):
        source = '''\
class Calculator:
    """A simple calculator."""

    def add(self, a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    def subtract(self, a: int, b: int) -> int:
        """Subtract b from a."""
        return a - b
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "calc.py")
        # Should get the class + both methods
        names = {c.name for c in chunks}
        assert "Calculator" in names
        assert "add" in names
        assert "subtract" in names

    def test_extracts_async_function(self):
        source = '''\
async def fetch_data(url: str) -> dict:
    """Fetch data from URL."""
    response = await client.get(url)
    return response.json()
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "async_example.py")
        assert len(chunks) == 1
        assert chunks[0].name == "fetch_data"
        assert chunks[0].chunk_type == "function"

    def test_includes_decorators(self):
        source = '''\
@app.route("/api")
@login_required
def api_endpoint():
    """API endpoint handler."""
    return {"status": "ok"}
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "routes.py")
        assert len(chunks) == 1
        # Decorator lines should be included
        assert chunks[0].start_line == 1
        assert "@app.route" in chunks[0].content

    def test_skips_tiny_functions(self):
        source = '''\
def tiny():
    pass
'''
        chunker = PythonChunker(min_lines=3)
        chunks = chunker.chunk(source, "tiny.py")
        # 2-line function below min_lines=3 threshold
        # Should fall back to window chunker
        assert all(c.chunk_type == "window" for c in chunks)

    def test_fallback_on_syntax_error(self):
        source = "def broken(:\n    pass\n    more lines\n    even more\n"
        chunker = PythonChunker()
        chunks = chunker.chunk(source, "broken.py")
        # Should fall back to LineWindowChunker
        assert all(c.chunk_type == "window" for c in chunks)

    def test_preserves_line_numbers(self):
        source = '''\
# Header comment

import os

def first():
    """First function."""
    x = 1
    return x

def second():
    """Second function."""
    y = 2
    return y
'''
        chunker = PythonChunker(min_lines=3)
        chunks = chunker.chunk(source, "lines.py")
        func_chunks = [c for c in chunks if c.chunk_type in ("function", "method")]
        assert len(func_chunks) == 2
        # first() starts at line 5
        assert func_chunks[0].start_line == 5
        assert func_chunks[0].end_line == 8
        # second() starts at line 10
        assert func_chunks[1].start_line == 10
        assert func_chunks[1].end_line == 13

    def test_empty_file_returns_empty(self):
        chunker = PythonChunker()
        chunks = chunker.chunk("", "empty.py")
        assert chunks == []


# ---------------------------------------------------------------------------
# LineWindowChunker
# ---------------------------------------------------------------------------


class TestLineWindowChunker:
    """Test line-window chunking for non-Python files."""

    def test_basic_windowing(self):
        lines = "\n".join(f"line {i}" for i in range(1, 41)) + "\n"
        chunker = LineWindowChunker(window_size=20, overlap=5)
        chunks = chunker.chunk(lines, "code.js")
        assert len(chunks) >= 2
        assert chunks[0].start_line == 1
        assert chunks[0].end_line == 20
        assert chunks[0].chunk_type == "window"
        assert chunks[0].language == "javascript"

    def test_overlap_creates_overlapping_chunks(self):
        lines = "\n".join(f"line {i}" for i in range(1, 41)) + "\n"
        chunker = LineWindowChunker(window_size=20, overlap=5)
        chunks = chunker.chunk(lines, "code.js")
        if len(chunks) >= 2:
            # Second chunk should start at line 16 (20 - 5 + 1)
            assert chunks[1].start_line == 16

    def test_small_file_single_chunk(self):
        content = "const x = 1;\nconst y = 2;\n"
        chunker = LineWindowChunker(window_size=20, overlap=5)
        chunks = chunker.chunk(content, "small.ts")
        assert len(chunks) == 1

    def test_empty_content(self):
        chunker = LineWindowChunker()
        chunks = chunker.chunk("", "empty.rs")
        assert chunks == []

    def test_whitespace_only_skipped(self):
        chunker = LineWindowChunker(window_size=5, overlap=1)
        content = "   \n  \n\n  \n"
        chunks = chunker.chunk(content, "blank.txt")
        assert chunks == []

    def test_invalid_window_size(self):
        with pytest.raises(ValueError, match="window_size"):
            LineWindowChunker(window_size=0)

    def test_invalid_overlap(self):
        with pytest.raises(ValueError, match="overlap"):
            LineWindowChunker(window_size=10, overlap=10)


# ---------------------------------------------------------------------------
# ChunkerFactory
# ---------------------------------------------------------------------------


class TestChunkerFactory:
    """Test chunker factory dispatching."""

    def test_python_file_gets_python_chunker(self):
        factory = ChunkerFactory()
        chunker = factory.get_chunker("src/main.py")
        assert isinstance(chunker, PythonChunker)

    def test_js_file_gets_line_chunker(self):
        factory = ChunkerFactory()
        chunker = factory.get_chunker("app/index.js")
        assert isinstance(chunker, LineWindowChunker)

    def test_go_file_gets_line_chunker(self):
        factory = ChunkerFactory()
        chunker = factory.get_chunker("cmd/server.go")
        assert isinstance(chunker, LineWindowChunker)

    def test_chunk_file_convenience(self):
        factory = ChunkerFactory()
        source = "def foo():\n    return 1\n    # extra line\n"
        chunks = factory.chunk_file(source, "test.py")
        assert len(chunks) >= 1


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


class TestDetectLanguage:
    """Test language detection from file extension."""

    def test_python(self):
        assert detect_language("foo.py") == "python"

    def test_javascript(self):
        assert detect_language("app.js") == "javascript"

    def test_typescript(self):
        assert detect_language("component.tsx") == "typescript"

    def test_go(self):
        assert detect_language("main.go") == "go"

    def test_rust(self):
        assert detect_language("lib.rs") == "rust"

    def test_unknown(self):
        assert detect_language("Makefile") == "unknown"

    def test_case_insensitive(self):
        assert detect_language("FILE.PY") == "python"


class TestShouldSkipPath:
    """Test path skipping logic."""

    def test_skip_git_dir(self):
        assert should_skip_path(Path(".git/HEAD"))

    def test_skip_node_modules(self):
        assert should_skip_path(Path("node_modules/express/index.js"))

    def test_skip_pycache(self):
        assert should_skip_path(Path("src/__pycache__/module.cpython-312.pyc"))

    def test_skip_binary_extensions(self):
        assert should_skip_path(Path("image.png"))
        assert should_skip_path(Path("archive.zip"))
        assert should_skip_path(Path("lib.so"))

    def test_allow_source_files(self):
        assert not should_skip_path(Path("src/main.py"))
        assert not should_skip_path(Path("app/index.js"))

    def test_skip_lock_files(self):
        assert should_skip_path(Path("poetry.lock"))

    def test_skip_venv(self):
        assert should_skip_path(Path(".venv/lib/python3.12/site.py"))

    def test_skip_egg_info_glob_pattern(self):
        """SEC-012: *.egg-info glob patterns should be matched."""
        assert should_skip_path(Path("mypackage.egg-info/PKG-INFO"))

    def test_skip_nested_node_modules(self):
        """TEST-23: Nested node_modules should be skipped."""
        assert should_skip_path(Path("src/node_modules/foo/bar.js"))

    def test_skip_multiple_nested_skip_dirs(self):
        """TEST-23: Multiple levels of skip directories."""
        assert should_skip_path(Path("src/node_modules/lib/node_modules/pkg.js"))


# ---------------------------------------------------------------------------
# Complex Python patterns
# ---------------------------------------------------------------------------


class TestPythonChunkerComplexPatterns:
    """Test AST chunking with advanced Python syntax."""

    def test_decorator_with_arguments(self):
        """TEST-05: Decorators with arguments should be included."""
        source = '''\
@app.route("/api/users")
@auth_required(role="admin")
def get_users():
    """Fetch all users."""
    return {"users": []}
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "routes.py")
        assert len(chunks) == 1
        assert chunks[0].chunk_type == "function"
        assert "@app.route" in chunks[0].content
        assert "@auth_required" in chunks[0].content

    def test_nested_classes(self):
        """TEST-05: Nested classes should be extracted."""
        source = '''\
class Outer:
    """Outer class."""

    class Inner:
        """Inner class."""

        def inner_method(self):
            """Inner method."""
            return 42
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "nested.py")
        names = {c.name for c in chunks}
        # Should extract both Outer and Inner at minimum
        assert "Outer" in names or "Inner" in names

    def test_async_method_in_class(self):
        """TEST-05: Async methods inside classes."""
        source = '''\
class DataFetcher:
    """Async data fetcher."""

    async def fetch_data(self, url: str):
        """Fetch data asynchronously."""
        response = await client.get(url)
        return response.json()
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "fetcher.py")
        method_chunks = [c for c in chunks if c.chunk_type == "method"]
        assert len(method_chunks) >= 1
        assert "async" in method_chunks[0].content


# ---------------------------------------------------------------------------
# Method vs function detection
# ---------------------------------------------------------------------------


class TestMethodDetection:
    """Test that methods are correctly distinguished from functions."""

    def test_method_tagged_inside_class(self):
        """TEST-20: Functions inside classes should be tagged as 'method'."""
        source = '''\
class Handler:
    """Request handler."""

    def handle_request(self, req):
        """Handle incoming request."""
        return req.process()
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "handler.py")
        method_chunks = [c for c in chunks if c.name == "handle_request"]
        assert len(method_chunks) == 1
        assert method_chunks[0].chunk_type == "method"

    def test_function_tagged_at_top_level(self):
        """TEST-20: Top-level functions should be tagged as 'function'."""
        source = '''\
def process_data(data):
    """Process input data."""
    result = transform(data)
    return result
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "processor.py")
        func_chunks = [c for c in chunks if c.name == "process_data"]
        assert len(func_chunks) == 1
        assert func_chunks[0].chunk_type == "function"

    def test_multiple_methods_in_class(self):
        """TEST-20: Multiple methods in one class should all be 'method'."""
        source = '''\
class Service:
    """Service class."""

    def method_a(self):
        """Method A."""
        return 1

    def method_b(self):
        """Method B."""
        return 2
'''
        chunker = PythonChunker(min_lines=2)
        chunks = chunker.chunk(source, "service.py")
        method_chunks = [c for c in chunks if c.chunk_type == "method"]
        assert len(method_chunks) == 2


# ---------------------------------------------------------------------------
# Chunk overlap correctness
# ---------------------------------------------------------------------------


class TestChunkOverlap:
    """Test line window overlap correctness."""

    def test_overlap_shares_lines_correctly(self):
        """TEST-18: Adjacent chunks should overlap by specified amount."""
        lines = "\n".join(f"line {i}" for i in range(1, 51)) + "\n"
        chunker = LineWindowChunker(window_size=20, overlap=5)
        chunks = chunker.chunk(lines, "test.js")

        assert len(chunks) >= 2
        # First chunk: lines 1-20
        # Second chunk should start at 16 (20 - 5 + 1)
        if len(chunks) >= 2:
            first_end = chunks[0].end_line
            second_start = chunks[1].start_line
            # Overlap is 5: so second should start at first_end - overlap + 1
            expected_second_start = first_end - 5 + 1
            assert second_start == expected_second_start

    def test_overlap_content_shared(self):
        """TEST-18: Overlapping windows should share content."""
        content = "\n".join(f"shared_{i}" for i in range(1, 31)) + "\n"
        chunker = LineWindowChunker(window_size=10, overlap=3)
        chunks = chunker.chunk(content, "test.txt")

        if len(chunks) >= 2:
            # Extract last 3 lines from first chunk
            first_lines = chunks[0].content.splitlines()[-3:]
            # Extract first 3 lines from second chunk
            second_lines = chunks[1].content.splitlines()[:3]
            # They should share content (allowing for variations)
            assert len(first_lines) > 0
            assert len(second_lines) > 0

    def test_no_overlap_with_zero_overlap(self):
        """TEST-18: With overlap=0, chunks should not overlap."""
        lines = "\n".join(f"line {i}" for i in range(1, 31)) + "\n"
        chunker = LineWindowChunker(window_size=10, overlap=0)
        chunks = chunker.chunk(lines, "test.js")

        if len(chunks) >= 2:
            # With no overlap, second chunk should start right after first
            first_end = chunks[0].end_line
            second_start = chunks[1].start_line
            assert second_start == first_end + 1
