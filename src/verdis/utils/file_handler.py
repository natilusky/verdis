"""File reading utilities for Verdis.

Handles reading source files with encoding detection,
size limits, and directory scanning.
"""

from __future__ import annotations

import os
from pathlib import Path

import structlog

logger = structlog.get_logger(__name__)

MAX_FILE_SIZE_KB = int(os.environ.get("VERDIS_MAX_FILE_SIZE_KB", "500"))

SUPPORTED_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".java",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".c",
    ".cpp",
    ".cs",
    ".swift",
    ".kt",
    ".sh",
    ".sql",
    ".html",
    ".css",
    ".yml",
    ".yaml",
    ".toml",
    ".json",
}

EXTENSION_TO_LANGUAGE = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".jsx": "jsx",
    ".tsx": "tsx",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".rb": "ruby",
    ".php": "php",
    ".c": "c",
    ".cpp": "cpp",
    ".cs": "csharp",
    ".swift": "swift",
    ".kt": "kotlin",
    ".sh": "bash",
    ".sql": "sql",
    ".html": "html",
    ".css": "css",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".toml": "toml",
    ".json": "json",
}


def detect_language(file_path: str | Path) -> str:
    """Detect programming language from file extension.

    Args:
        file_path: Path to the source file.

    Returns:
        Language identifier string.
    """
    ext = Path(file_path).suffix.lower()
    return EXTENSION_TO_LANGUAGE.get(ext, "text")


def read_file(path: str | Path, *, max_size_kb: int | None = None) -> str:
    """Read a source file with size and encoding safety.

    Args:
        path: Path to the file.
        max_size_kb: Override for maximum file size in KB.

    Returns:
        File contents as string.

    Raises:
        FileNotFoundError: If file doesn't exist.
        ValueError: If file exceeds size limit.
    """
    file_path = Path(path)
    if not file_path.exists():
        msg = f"File not found: {file_path}"
        raise FileNotFoundError(msg)

    if not file_path.is_file():
        msg = f"Not a file: {file_path}"
        raise ValueError(msg)

    limit = max_size_kb if max_size_kb is not None else MAX_FILE_SIZE_KB
    size_kb = file_path.stat().st_size / 1024
    if size_kb > limit:
        logger.warning(
            "large_file_skipped",
            path=str(file_path),
            size_kb=round(size_kb, 1),
            limit_kb=limit,
        )
        msg = f"File too large ({size_kb:.0f}KB > {limit}KB limit): {file_path}"
        raise ValueError(msg)

    # Read with replacement for invalid bytes, but warn if any were found
    raw_bytes = file_path.read_bytes()
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        logger.warning(
            "encoding_replacement",
            path=str(file_path),
            message="File contains invalid UTF-8 bytes; replaced with U+FFFD.",
        )
        return raw_bytes.decode("utf-8", errors="replace")


def read_directory(
    path: str | Path,
    max_files: int = 50,
) -> list[tuple[str, str]]:
    """Read source files from a directory.

    Args:
        path: Directory path.
        max_files: Maximum number of files to read.

    Returns:
        List of (file_path, content) tuples.
    """
    dir_path = Path(path)
    if not dir_path.is_dir():
        msg = f"Not a directory: {dir_path}"
        raise NotADirectoryError(msg)

    skip_dirs = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        "dist",
        "build",
        ".eggs",
    }

    results: list[tuple[str, str]] = []
    for file_path in sorted(dir_path.rglob("*")):
        if len(results) >= max_files:
            logger.info("max_files_reached", limit=max_files)
            break

        if any(part in skip_dirs for part in file_path.parts):
            continue

        if not file_path.is_file():
            continue

        if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        try:
            content = read_file(file_path)
            results.append((str(file_path), content))
        except (ValueError, UnicodeDecodeError) as e:
            logger.debug("file_skipped", path=str(file_path), reason=str(e))

    return results
