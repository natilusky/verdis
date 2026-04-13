"""Tests for plist generation and validation in the daemon CLI."""

from __future__ import annotations

import plistlib
import string

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from verdis.cli.daemon import generate_plist, validate_plist_string

# ---------------------------------------------------------------------------
# generate_plist structural tests
# ---------------------------------------------------------------------------


class TestGeneratePlist:
    """Verify generated plist is well-formed and contains required keys."""

    def test_plist_is_parseable(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/project")
        parsed = plistlib.loads(raw)
        assert isinstance(parsed, dict)

    def test_required_keys_present(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/project")
        parsed = plistlib.loads(raw)

        assert "Label" in parsed
        assert "ProgramArguments" in parsed
        assert "ProcessType" in parsed

    def test_label_value(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/project")
        parsed = plistlib.loads(raw)
        assert parsed["Label"] == "com.verdis.daemon"

    def test_program_arguments_first_is_absolute_path(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/project")
        parsed = plistlib.loads(raw)

        prog_args = parsed["ProgramArguments"]
        assert isinstance(prog_args, list)
        assert len(prog_args) > 0
        assert prog_args[0].startswith(
            "/"
        ), f"ProgramArguments[0] must be absolute, got: {prog_args[0]!r}"

    def test_process_type_is_background(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/project")
        parsed = plistlib.loads(raw)
        assert parsed["ProcessType"] == "Background"

    def test_low_priority_io(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/project")
        parsed = plistlib.loads(raw)
        assert parsed["LowPriorityIO"] is True

    def test_keep_alive_structure(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/project")
        parsed = plistlib.loads(raw)
        assert "KeepAlive" in parsed
        assert parsed["KeepAlive"] == {"SuccessfulExit": False}

    def test_program_arguments_contain_project_dir(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/myproject")
        parsed = plistlib.loads(raw)
        prog_args = parsed["ProgramArguments"]
        assert "/Users/dev/myproject" in prog_args

    def test_stdout_stderr_paths_present(self) -> None:
        raw = generate_plist("/usr/local/bin/uv", "/Users/dev/project")
        parsed = plistlib.loads(raw)
        assert "StandardOutPath" in parsed
        assert "StandardErrorPath" in parsed


# ---------------------------------------------------------------------------
# validate_plist_string security tests
# ---------------------------------------------------------------------------


class TestValidatePlistString:
    """Verify the validator catches dangerous string values."""

    def test_safe_value_passes(self) -> None:
        result = validate_plist_string("/usr/local/bin/uv", "uv_path")
        assert result == "/usr/local/bin/uv"

    def test_null_byte_rejected(self) -> None:
        with pytest.raises(ValueError, match="null bytes"):
            validate_plist_string("/usr/local/bin/\x00uv", "uv_path")

    def test_path_traversal_rejected(self) -> None:
        with pytest.raises(ValueError, match="path traversal"):
            validate_plist_string("/usr/../etc/passwd", "path")

    def test_control_characters_rejected(self) -> None:
        with pytest.raises(ValueError, match="control characters"):
            validate_plist_string("/usr/local/bin/\tuv", "uv_path")

    def test_newline_rejected(self) -> None:
        with pytest.raises(ValueError, match="control characters"):
            validate_plist_string("/usr/local/bin/uv\n", "uv_path")

    def test_semicolon_rejected(self) -> None:
        with pytest.raises(ValueError, match="disallowed characters"):
            validate_plist_string("/usr/local/bin/uv; rm -rf /", "uv_path")

    def test_backtick_rejected(self) -> None:
        with pytest.raises(ValueError, match="disallowed characters"):
            validate_plist_string("`whoami`", "field")

    def test_dollar_rejected(self) -> None:
        with pytest.raises(ValueError, match="disallowed characters"):
            validate_plist_string("${HOME}/bin", "field")

    def test_pipe_rejected(self) -> None:
        with pytest.raises(ValueError, match="disallowed characters"):
            validate_plist_string("/bin/cat | /bin/sh", "field")

    def test_spaces_in_paths_allowed(self) -> None:
        result = validate_plist_string("/Users/my user/bin/uv", "uv_path")
        assert result == "/Users/my user/bin/uv"

    def test_hyphens_allowed(self) -> None:
        result = validate_plist_string("/usr/local/bin/uv-tool", "path")
        assert result == "/usr/local/bin/uv-tool"


# ---------------------------------------------------------------------------
# Hypothesis: random strings should be caught by validator
# ---------------------------------------------------------------------------


# Strategy: strings that contain at least one dangerous character
_dangerous_chars = st.sampled_from(
    list("\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f")
    + list(";`$|&(){}<>!@#%^*+=~[]\\?'\",")
)


class TestValidatePlistStringHypothesis:
    """Hypothesis: random strings with dangerous chars are rejected."""

    @given(
        prefix=st.text(
            alphabet=string.ascii_letters + string.digits + "/._- ",
            min_size=1,
            max_size=50,
        ),
        bad_char=_dangerous_chars,
        suffix=st.text(
            alphabet=string.ascii_letters + string.digits + "/._- ",
            min_size=0,
            max_size=50,
        ),
    )
    @settings(max_examples=100)
    def test_dangerous_chars_always_rejected(
        self,
        prefix: str,
        bad_char: str,
        suffix: str,
    ) -> None:
        """Any string containing a dangerous character must be rejected."""
        dangerous_value = prefix + bad_char + suffix
        with pytest.raises(ValueError, match="Invalid.*test_field"):
            validate_plist_string(dangerous_value, "test_field")

    @given(
        value=st.text(
            alphabet=string.ascii_letters + string.digits + "/._- ",
            min_size=1,
            max_size=100,
        ),
    )
    @settings(max_examples=50)
    def test_safe_strings_always_accepted(self, value: str) -> None:
        """Strings consisting only of safe characters should pass validation."""
        # Filter out path traversal which is a separate check
        from hypothesis import assume

        assume(".." not in value)

        result = validate_plist_string(value, "test_field")
        assert result == value
