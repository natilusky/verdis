"""Tests for file handler utilities."""

from __future__ import annotations

import pytest

from verdis.utils.file_handler import detect_language, read_directory, read_file


class TestDetectLanguage:
    def test_python(self):
        assert detect_language("main.py") == "python"

    def test_javascript(self):
        assert detect_language("app.js") == "javascript"

    def test_typescript(self):
        assert detect_language("index.ts") == "typescript"

    def test_unknown_extension(self):
        assert detect_language("file.xyz") == "text"


class TestReadFile:
    def test_reads_file_content(self, tmp_path):
        f = tmp_path / "test.py"
        f.write_text("hello = 'world'\n")
        assert "hello" in read_file(f)

    def test_raises_on_missing_file(self):
        with pytest.raises(FileNotFoundError):
            read_file("/nonexistent/file.py")

    def test_raises_on_large_file(self, tmp_path):
        f = tmp_path / "big.py"
        f.write_text("x" * 600_000)  # >500KB
        with pytest.raises(ValueError, match="too large"):
            read_file(f)

    def test_raises_on_directory(self, tmp_path):
        with pytest.raises(ValueError, match="Not a file"):
            read_file(tmp_path)


class TestReadDirectory:
    def test_reads_python_files(self, tmp_path):
        (tmp_path / "a.py").write_text("a = 1\n")
        (tmp_path / "b.py").write_text("b = 2\n")
        results = read_directory(tmp_path)
        assert len(results) == 2

    def test_skips_unsupported_extensions(self, tmp_path):
        (tmp_path / "a.py").write_text("a = 1\n")
        (tmp_path / "b.xyz").write_text("skip me\n")
        results = read_directory(tmp_path)
        assert len(results) == 1

    def test_respects_max_files(self, tmp_path):
        for i in range(10):
            (tmp_path / f"f{i}.py").write_text(f"x = {i}\n")
        results = read_directory(tmp_path, max_files=3)
        assert len(results) == 3

    def test_skips_venv_directory(self, tmp_path):
        venv = tmp_path / ".venv"
        venv.mkdir()
        (venv / "lib.py").write_text("hidden\n")
        (tmp_path / "main.py").write_text("visible\n")
        results = read_directory(tmp_path)
        assert len(results) == 1

    def test_raises_on_non_directory(self, tmp_path):
        f = tmp_path / "file.py"
        f.write_text("x\n")
        with pytest.raises(NotADirectoryError):
            read_directory(f)
