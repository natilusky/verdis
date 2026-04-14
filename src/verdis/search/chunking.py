"""Code chunking strategies for the search pipeline.

Provides AST-based chunking for Python and line-window chunking
as a fallback for other languages. Each chunker preserves line
number ranges so results can be mapped back to source files.
"""

from __future__ import annotations

import ast
import dataclasses
import fnmatch
from abc import ABC, abstractmethod
from pathlib import Path

import structlog

logger = structlog.get_logger(__name__)

# File extensions → language name mapping
LANGUAGE_MAP: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".cpp": "cpp",
    ".h": "c",
    ".hpp": "cpp",
    ".rb": "ruby",
    ".sh": "shell",
    ".bash": "shell",
    ".sql": "sql",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".json": "json",
    ".md": "markdown",
    ".html": "html",
    ".css": "css",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".lua": "lua",
    ".r": "r",
    ".R": "r",
    ".php": "php",
}

# Extensions to skip entirely (binary, generated, etc.)
SKIP_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pyc",
        ".pyo",
        ".so",
        ".dll",
        ".dylib",
        ".o",
        ".a",
        ".exe",
        ".bin",
        ".wasm",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".svg",
        ".ico",
        ".bmp",
        ".webp",
        ".mp3",
        ".mp4",
        ".wav",
        ".avi",
        ".mov",
        ".zip",
        ".tar",
        ".gz",
        ".bz2",
        ".xz",
        ".7z",
        ".rar",
        ".pdf",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".pptx",
        ".db",
        ".sqlite",
        ".sqlite3",
        ".lock",
    }
)

# Directories to always skip
SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".pyright",
        ".tox",
        ".nox",
        ".eggs",
        "*.egg-info",
        "venv",
        ".venv",
        "env",
        ".env",
        "dist",
        "build",
        "_build",
        ".next",
        ".nuxt",
        ".output",
        "target",  # Rust/Java build output
        "vendor",
        "coverage",
        "htmlcov",
        ".coverage",
    }
)

# Max file size to index (10 MB)
MAX_FILE_SIZE: int = 10 * 1024 * 1024


@dataclasses.dataclass(frozen=True, slots=True)
class Chunk:
    """A chunk of code extracted from a source file.

    Attributes:
        file_path: Relative path to the source file.
        start_line: 1-based start line in the source file.
        end_line: 1-based end line (inclusive).
        content: The actual source code text.
        chunk_type: Category — "function", "class", "method", or "window".
        language: Detected programming language.
        name: Optional name (function/class name for AST chunks).
    """

    file_path: str
    start_line: int
    end_line: int
    content: str
    chunk_type: str
    language: str
    name: str = ""


class ChunkerBase(ABC):
    """Abstract base for code chunking strategies."""

    @abstractmethod
    def chunk(self, content: str, file_path: str) -> list[Chunk]:
        """Split source code into chunks.

        Args:
            content: The file's full text content.
            file_path: Relative path for metadata.

        Returns:
            List of Chunk objects with line ranges.
        """


class PythonChunker(ChunkerBase):
    """AST-based chunker for Python source files.

    Extracts top-level functions, classes, and methods as individual
    chunks. Falls back to line-window chunking if AST parsing fails.
    """

    def __init__(self, min_lines: int = 3) -> None:
        self._min_lines = min_lines
        self._fallback = LineWindowChunker()

    def chunk(self, content: str, file_path: str) -> list[Chunk]:
        """Parse Python source and extract function/class chunks.

        Args:
            content: Python source code.
            file_path: Relative path for metadata.

        Returns:
            List of Chunk objects for each function, class, and method.
        """
        try:
            tree = ast.parse(content)
        except SyntaxError:
            logger.debug("python_ast_parse_failed", file=file_path)
            return self._fallback.chunk(content, file_path)

        lines = content.splitlines(keepends=True)
        chunks: list[Chunk] = []

        # Pre-compute method identifiers to avoid O(N^2) re-parsing.
        # Collect (lineno, name) tuples of functions that are direct
        # children of classes. This avoids re-parsing the AST in
        # _extract_node() for every function node.
        method_ids: set[tuple[int, str]] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                        method_ids.add((child.lineno, child.name))

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                chunk = self._extract_node(node, lines, file_path, "function", method_ids)
                if chunk is not None:
                    chunks.append(chunk)
            elif isinstance(node, ast.ClassDef):
                chunk = self._extract_node(node, lines, file_path, "class", method_ids)
                if chunk is not None:
                    chunks.append(chunk)

        # If no meaningful chunks found, fall back to window chunking
        if not chunks:
            return self._fallback.chunk(content, file_path)

        # Sort by start line for consistent ordering
        chunks.sort(key=lambda c: c.start_line)
        return chunks

    def _extract_node(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
        lines: list[str],
        file_path: str,
        chunk_type: str,
        method_ids: set[tuple[int, str]] | None = None,
    ) -> Chunk | None:
        """Extract a single AST node as a chunk.

        Args:
            node: The AST node (function or class).
            lines: All source lines (with line endings).
            file_path: Relative path for metadata.
            chunk_type: "function", "class", or "method".
            method_ids: Set of (lineno, name) tuples identifying methods.
                        If None, all functions are treated as functions
                        (used for backward compatibility).

        Returns:
            A Chunk, or None if the node is too small.
        """
        start = node.lineno
        end = node.end_lineno or node.lineno

        if end - start + 1 < self._min_lines:
            return None

        # Determine if this is a method (nested inside a class)
        # by checking the pre-computed method_ids set.
        actual_type = chunk_type
        if (
            chunk_type == "function"
            and method_ids is not None
            and (node.lineno, node.name) in method_ids
        ):
            actual_type = "method"

        # Include decorator lines (decorators come before the def/class)
        if node.decorator_list:
            start = min(d.lineno for d in node.decorator_list)

        chunk_lines = lines[start - 1 : end]
        content = "".join(chunk_lines)

        return Chunk(
            file_path=file_path,
            start_line=start,
            end_line=end,
            content=content,
            chunk_type=actual_type,
            language="python",
            name=node.name,
        )


class LineWindowChunker(ChunkerBase):
    """Line-window chunker for non-Python files.

    Splits files into overlapping windows of fixed line count.
    Overlap ensures that code spanning window boundaries is
    still captured in at least one chunk.

    Note: Creates many small frozen dataclass objects during chunking.
    This is acceptable for typical file sizes (<10MB) and the
    immutability provides thread-safety guarantees.
    """

    def __init__(self, window_size: int = 20, overlap: int = 5) -> None:
        if window_size < 1:
            msg = f"window_size must be >= 1, got {window_size}"
            raise ValueError(msg)
        if overlap < 0 or overlap >= window_size:
            msg = f"overlap must be in [0, {window_size}), got {overlap}"
            raise ValueError(msg)
        self._window_size = window_size
        self._overlap = overlap

    def chunk(self, content: str, file_path: str) -> list[Chunk]:
        """Split content into overlapping line windows.

        Args:
            content: Source code text.
            file_path: Relative path for metadata.

        Returns:
            List of Chunk objects covering the file.
        """
        lines = content.splitlines(keepends=True)
        if not lines:
            return []

        language = detect_language(file_path)
        chunks: list[Chunk] = []
        step = self._window_size - self._overlap
        i = 0

        while i < len(lines):
            end_idx = min(i + self._window_size, len(lines))
            chunk_lines = lines[i:end_idx]
            chunk_content = "".join(chunk_lines)

            # Skip empty or whitespace-only chunks
            if chunk_content.strip():
                chunks.append(
                    Chunk(
                        file_path=file_path,
                        start_line=i + 1,
                        end_line=end_idx,
                        content=chunk_content,
                        chunk_type="window",
                        language=language,
                    )
                )

            i += step
            # Avoid creating a tiny trailing chunk
            if i < len(lines) and len(lines) - i < self._overlap:
                break

        return chunks


class ChunkerFactory:
    """Factory that selects the appropriate chunker based on file extension.

    Supports registration of custom language-specific chunkers without
    modifying the class.
    """

    def __init__(
        self,
        window_size: int = 20,
        overlap: int = 5,
        min_python_lines: int = 3,
    ) -> None:
        self._python_chunker = PythonChunker(min_lines=min_python_lines)
        self._line_chunker = LineWindowChunker(
            window_size=window_size,
            overlap=overlap,
        )
        # Dictionary for custom registered chunkers
        self._custom_chunkers: dict[str, ChunkerBase] = {}

    def register_chunker(self, extension: str, chunker: ChunkerBase) -> None:
        """Register a custom chunker for a file extension.

        Args:
            extension: File extension (e.g., ".js", ".go").
                      Must start with a dot.
            chunker: The ChunkerBase instance to use for this extension.

        Raises:
            ValueError: If extension does not start with a dot.
        """
        if not extension.startswith("."):
            msg = f"extension must start with a dot, got {extension!r}"
            raise ValueError(msg)
        ext_lower = extension.lower()
        self._custom_chunkers[ext_lower] = chunker
        logger.debug(
            "chunker_registered",
            extension=ext_lower,
            chunker_type=type(chunker).__name__,
        )

    def get_chunker(self, file_path: str) -> ChunkerBase:
        """Return the appropriate chunker for a file.

        Args:
            file_path: Path to the source file.

        Returns:
            Registered chunker for the extension, PythonChunker for .py,
            or LineWindowChunker as fallback.
        """
        ext = Path(file_path).suffix.lower()

        # Check custom chunkers first
        if ext in self._custom_chunkers:
            return self._custom_chunkers[ext]

        # Then check built-in Python chunker
        if ext == ".py":
            return self._python_chunker

        # Fall back to line-window chunker
        return self._line_chunker

    def chunk_file(self, content: str, file_path: str) -> list[Chunk]:
        """Convenience method: detect language and chunk in one call.

        Args:
            content: File content.
            file_path: Relative path.

        Returns:
            List of chunks.
        """
        chunker = self.get_chunker(file_path)
        return chunker.chunk(content, file_path)


def detect_language(file_path: str) -> str:
    """Detect programming language from file extension.

    Args:
        file_path: Path to detect language for.

    Returns:
        Language name string, or "unknown" for unrecognized extensions.
    """
    ext = Path(file_path).suffix.lower()
    return LANGUAGE_MAP.get(ext, "unknown")


def should_skip_path(path: Path) -> bool:
    """Check if a path should be skipped during indexing.

    Handles both exact directory matches and glob patterns
    (e.g., "*.egg-info") in SKIP_DIRS.

    Args:
        path: Path to check.

    Returns:
        True if the path should be skipped.
    """
    # Check directory components
    for part in path.parts:
        # Exact match first (fast path)
        if part in SKIP_DIRS:
            return True
        # Then check glob patterns for entries containing wildcards
        for skip_pattern in SKIP_DIRS:
            if ("*" in skip_pattern or "?" in skip_pattern) and fnmatch.fnmatch(part, skip_pattern):
                return True

    # Check extension
    return path.suffix.lower() in SKIP_EXTENSIONS
