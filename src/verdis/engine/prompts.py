"""Prompt builder for code analysis with Jinja2 templating and context management.

Constructs analysis prompts by combining templates, code, search results,
and metadata. Manages context window truncation via token estimation.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING

import jinja2
import jinja2.sandbox
import structlog

if TYPE_CHECKING:
    from verdis.search.models import SearchResult

logger = structlog.get_logger(__name__)

# Conservative token estimation: ~3 chars per token for code
CHARS_PER_TOKEN = 3

DEFAULT_SYSTEM_PROMPT = (
    "You are a senior code reviewer conducting thorough analysis. "
    "Your goal is to identify issues related to security, performance, "
    "architecture, maintainability, and error handling. "
    "Provide structured, actionable findings."
)

DEFAULT_ANALYSIS_TEMPLATE = """\
You are a senior code reviewer analyzing the following file.

## File Information
- **Path**: {{ file_path }}
- **Language**: {{ language }}
- **Lines**: {{ line_count }}

## Project Context
{{ project_context }}

## Search Context
{{ search_context }}

## Code to Analyze
```{{ language }}
{{ code_snippet }}
```

## Output Format
Respond ONLY with a valid JSON array of finding objects. No explanation text \
before or after.

```json
[
  {
    "file_path": "{{ file_path }}",
    "line_start": 0,
    "line_end": 0,
    "severity": "MEDIUM",
    "confidence": "Likely",
    "title": "Example issue",
    "description": "Detailed explanation of the issue.",
    "evidence": "Relevant code snippet",
    "suggestion": "How to fix this issue",
    "rule_id": "CAT001"
  }
]
```
"""


class PromptBuilder:
    """Build analysis prompts with template rendering and context management.

    Uses Jinja2 for flexible template composition, manages context window
    truncation based on token limits, and handles multiple template sources.
    """

    def __init__(
        self,
        template_dir: Path | None = None,
        max_context_tokens: int = 4096,
    ) -> None:
        """Initialize the PromptBuilder.

        Args:
            template_dir: Optional directory for loading Jinja2 templates.
                If provided, enables FileSystemLoader.
            max_context_tokens: Maximum tokens for generated prompts.
                Default is 4096 (~16KB at 4 chars/token).
        """
        self.template_dir = template_dir
        self.max_context_tokens = max_context_tokens

        # Create sandboxed Jinja2 environment for security
        if template_dir:
            loader = jinja2.FileSystemLoader(str(template_dir))
        else:
            loader = jinja2.DictLoader({})

        self.jinja_env = jinja2.sandbox.SandboxedEnvironment(
            loader=loader,
            trim_blocks=True,
            lstrip_blocks=True,
            autoescape=jinja2.select_autoescape(
                enabled_extensions=("md", "j2"),
                default_for_string=True,
            ),
        )

        logger.info(
            "prompt_builder_initialized",
            template_dir=str(template_dir) if template_dir else None,
            max_context_tokens=max_context_tokens,
        )

    def load_template(self, template_path: Path | str) -> jinja2.Template:
        """Load a Jinja2 template from file.

        Args:
            template_path: Path to .md or .j2 template file.

        Returns:
            Compiled Jinja2 Template object.

        Raises:
            FileNotFoundError: If template file does not exist.
            jinja2.TemplateError: If template has syntax errors.
        """
        path = Path(template_path)

        if not path.exists():
            msg = f"Template file not found: {path}"
            logger.error("template_load_failed", path=str(path))
            raise FileNotFoundError(msg)

        content = path.read_text(encoding="utf-8")
        template = self.jinja_env.from_string(content)

        logger.info("template_loaded", path=str(path))
        return template

    def load_template_from_string(self, template_str: str) -> jinja2.Template:
        """Load a Jinja2 template from a string.

        Args:
            template_str: Jinja2 template as a string.

        Returns:
            Compiled Jinja2 Template object.

        Raises:
            jinja2.TemplateError: If template has syntax errors.
        """
        return self.jinja_env.from_string(template_str)

    def build_analysis_prompt(
        self,
        code: str,
        file_path: str,
        language: str,
        template: str | None = None,
        search_context: list[SearchResult] | None = None,
        project_context: str = "",
        max_findings: int = 20,
    ) -> str:
        """Build a complete analysis prompt for code review.

        Combines template, code, search results, and metadata into a
        single prompt string. Manages context window by truncating code
        and search context based on token limits.

        Args:
            code: Source code to analyze.
            file_path: Path to the source file (relative or absolute).
            language: Programming language or file type.
            template: Optional template string (Jinja2 format).
                If None, uses DEFAULT_ANALYSIS_TEMPLATE.
            search_context: Optional list of SearchResult objects
                from semantic/BM25 search for added context.
            project_context: Additional project-level context or notes.
            max_findings: Maximum findings to expect in the output.

        Returns:
            Rendered prompt string ready for LLM inference.

        Raises:
            jinja2.TemplateError: If template rendering fails.
        """
        # Use default template if none provided
        template_str = template or DEFAULT_ANALYSIS_TEMPLATE

        # Format search context
        search_context_str = self._format_search_context(search_context or [])

        # Count lines in code (for metadata)
        line_count = code.count("\n") + 1 if code else 1

        # Estimate initial prompt size (code + context)
        initial_content = code + search_context_str + project_context
        initial_tokens = self.estimate_tokens(initial_content)

        # Truncate if necessary
        if initial_tokens > self.max_context_tokens:
            logger.info(
                "context_truncation_needed",
                initial_tokens=initial_tokens,
                max_tokens=self.max_context_tokens,
            )
            code = self._truncate_to_token_limit(
                code,
                int(self.max_context_tokens * 0.6),
            )
            search_context_str = self._truncate_to_token_limit(
                search_context_str,
                int(self.max_context_tokens * 0.3),
            )

        # Render template
        template_obj = self.load_template_from_string(template_str)
        rendered = template_obj.render(
            file_path=file_path,
            language=language,
            code_snippet=code,
            project_context=project_context or "No additional context.",
            search_context=search_context_str or "No search context.",
            max_findings=max_findings,
            line_count=line_count,
        )

        logger.info(
            "prompt_built",
            file_path=file_path,
            language=language,
            final_tokens=self.estimate_tokens(rendered),
        )

        return rendered

    def _truncate_to_token_limit(self, text: str, max_tokens: int) -> str:
        """Truncate text to fit within a token limit.

        Uses a heuristic: CHARS_PER_TOKEN (conservative for code).
        Attempts to truncate at line boundaries to preserve readability.

        Args:
            text: Text to truncate.
            max_tokens: Maximum tokens allowed.

        Returns:
            Truncated text (may be shorter if fewer lines available).
        """
        if not text:
            return ""

        max_chars = max_tokens * CHARS_PER_TOKEN
        if len(text) <= max_chars:
            return text

        # Try to truncate at line boundary
        truncated = text[:max_chars]
        last_newline = truncated.rfind("\n")

        if last_newline > 0:
            return truncated[:last_newline] + "\n[... truncated ...]"

        return truncated + "\n[... truncated ...]"

    def _format_search_context(self, results: list[SearchResult]) -> str:
        """Format search results into readable context string.

        Groups results by file and includes snippets with line numbers.

        Args:
            results: List of SearchResult objects from search.

        Returns:
            Formatted context string, or empty string if no results.
        """
        if not results:
            return ""

        lines = ["## Retrieved Context"]
        grouped: dict[str, list[SearchResult]] = {}

        for result in results:
            if result.file_path not in grouped:
                grouped[result.file_path] = []
            grouped[result.file_path].append(result)

        for file_path in sorted(grouped.keys()):
            lines.append(f"\n**File**: {file_path}")
            for result in grouped[file_path]:
                lines.append(
                    f"  Lines {result.start_line}-{result.end_line} (score: {result.score:.2f}):"
                )
                lines.extend(f"    {code_line}" for code_line in result.content.split("\n"))

        return "\n".join(lines)

    def estimate_tokens(self, text: str) -> int:
        """Estimate token count for text.

        Uses heuristic: divide character count by CHARS_PER_TOKEN
        (conservative 3 for code). This estimation is a rough approximation
        and may not match actual tokenizer behavior (e.g., tiktoken).
        For code, 3 chars/token is more conservative than the 4-chars/token
        rule. Add safety margin: target 90% of max_context_tokens to ensure
        room for template formatting.

        Args:
            text: Text to estimate.

        Returns:
            Estimated token count (integer).
        """
        if not text:
            return 0
        return math.ceil(len(text) / CHARS_PER_TOKEN)
