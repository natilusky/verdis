# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportMissingTypeStubs=false
"""Tree-sitter AST grounding validation for findings.

Validates LLM-generated findings against the actual AST of the source file.
This is the highest-impact anti-hallucination technique: it catches fabricated
symbol names and out-of-bounds line references.

Currently supports Python (via the built-in `ast` module). Other languages
return a neutral score of 0.5 so the pipeline can continue without blocking.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)

# Words that appear frequently in English prose and should not be treated as
# symbol references even though they match the identifier regex.
_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "is",
        "in",
        "a",
        "an",
        "of",
        "to",
        "and",
        "or",
        "not",
        "for",
        "with",
        "on",
        "at",
        "by",
        "as",
        "be",
        "it",
        "if",
        "do",
        "no",
        "up",
        "so",
        "we",
        "he",
        "she",
        "they",
        "this",
        "that",
        "from",
        "into",
        "was",
        "are",
        "has",
        "have",
        "been",
        "will",
        "can",
        "should",
        "may",
        "might",
        "must",
        "which",
        "when",
        "where",
        "how",
        "what",
        "all",
        "any",
        "some",
        "each",
        "but",
        "also",
        "than",
        "then",
        "there",
        "their",
        "its",
        "use",
        "used",
        "using",
        "call",
        "calls",
        "called",
        # domain-specific noise words
        "function",
        "class",
        "method",
        "issue",
        "bug",
        "error",
        "warning",
        "found",
        "line",
        "code",
        "file",
        "value",
        "type",
        "return",
        "result",
        "object",
        "instance",
        "variable",
        "parameter",
        "argument",
        "module",
        "import",
        "package",
        "missing",
        "invalid",
        "incorrect",
        "check",
        "fix",
        "could",
        "would",
        "does",
        "make",
        "get",
        "set",
        "add",
        "remove",
        "create",
        "delete",
        "update",
        "read",
        "write",
        "open",
        "close",
        "path",
        "name",
        "key",
        "item",
        "list",
        "dict",
        "tuple",
        "string",
        "number",
        "boolean",
        "none",
        "true",
        "false",
        "self",
        "cls",
        "args",
        "kwargs",
    }
)

# AST node types that represent meaningful code constructs (not just containers).
_MEANINGFUL_NODE_TYPES: frozenset[str] = frozenset(
    {
        "FunctionDef",
        "AsyncFunctionDef",
        "ClassDef",
        "Return",
        "Assign",
        "AugAssign",
        "AnnAssign",
        "If",
        "For",
        "AsyncFor",
        "While",
        "With",
        "AsyncWith",
        "Try",
        "TryStar",
        "Raise",
        "Import",
        "ImportFrom",
        "Delete",
        "Assert",
        "Expr",
        "Call",
        "Yield",
        "YieldFrom",
        "Await",
        "Match",
        "Global",
        "Nonlocal",
        "Pass",
        "Break",
        "Continue",
    }
)

# Regex for extracting identifier-like tokens from free text.
_IDENTIFIER_RE: re.Pattern[str] = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")


@dataclass
class GroundingResult:
    """Result of an AST grounding validation check.

    Attributes:
        symbol_exists: At least one symbol referenced in the finding
            title/description was found in the source AST.
        line_maps_to_node: The finding's start line corresponds to a
            meaningful AST node (not just the module root).
        line_in_bounds: The finding's line range is within the actual
            line count of the source file.
        symbols_found: All top-level symbol names extracted from the
            source AST (functions, classes, imports, variables).
        score: Aggregate confidence score in [0.0, 1.0]. Higher means
            the finding is better grounded in the AST.
    """

    symbol_exists: bool
    line_maps_to_node: bool
    line_in_bounds: bool
    symbols_found: set[str] = field(default_factory=set[str])
    score: float = 0.5

    @property
    def passed(self) -> bool:
        """Return True when the score meets the acceptance threshold."""
        return self.score >= 0.5


class ASTGroundingValidator:
    """Validates LLM findings against the source file's AST.

    Uses Python's built-in ``ast`` module for Python files and returns a
    neutral score for unsupported languages so downstream consumers can
    continue without being blocked.

    Example::

        validator = ASTGroundingValidator()
        result = validator.validate(finding, source_code, "python")
        if not result.passed:
            logger.warning("finding_likely_hallucinated", score=result.score)
    """

    def validate(
        self,
        finding: Finding,
        source_code: str,
        language: str,
    ) -> GroundingResult:
        """Validate a finding against the AST of the given source code.

        Args:
            finding: The LLM-generated finding to validate.
            source_code: Full source code text of the file.
            language: Programming language of the source (e.g. "python").

        Returns:
            A :class:`GroundingResult` describing how well the finding is
            grounded in the actual AST.  For unsupported languages the score
            is 0.5 (neutral) and all boolean flags are set to ``True`` so the
            finding is not penalised.
        """
        normalized_lang = language.lower().strip()

        if normalized_lang != "python":
            logger.debug(
                "ast_grounding_unsupported_language",
                language=language,
                finding_title=finding.title,
            )
            return GroundingResult(
                symbol_exists=True,
                line_maps_to_node=True,
                line_in_bounds=True,
                symbols_found=set(),
                score=0.5,
            )

        # Attempt to parse the Python source.
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            logger.warning(
                "ast_grounding_parse_error",
                finding_title=finding.title,
            )
            return GroundingResult(
                symbol_exists=True,
                line_maps_to_node=True,
                line_in_bounds=True,
                symbols_found=set(),
                score=0.5,
            )

        source_lines = source_code.splitlines()
        total_lines = len(source_lines)

        symbols_found = self._extract_ast_symbols(tree)

        line_in_bounds = self._check_line_in_bounds(
            finding.line_start, finding.line_end, total_lines
        )
        line_maps_to_node = self._check_line_maps_to_node(finding.line_start, tree)
        symbol_exists = self._check_symbol_exists(finding, symbols_found)

        score = self._compute_score(line_in_bounds, line_maps_to_node, symbol_exists)

        logger.debug(
            "ast_grounding_result",
            finding_title=finding.title,
            line_in_bounds=line_in_bounds,
            line_maps_to_node=line_maps_to_node,
            symbol_exists=symbol_exists,
            score=score,
        )

        return GroundingResult(
            symbol_exists=symbol_exists,
            line_maps_to_node=line_maps_to_node,
            line_in_bounds=line_in_bounds,
            symbols_found=symbols_found,
            score=score,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_ast_symbols(self, tree: ast.Module) -> set[str]:
        """Walk the AST and collect all named symbols.

        Collects:
        - Function and async-function definition names (all nesting levels)
        - Class definition names
        - ``import X`` module names
        - ``from X import Y`` imported names (and their aliases)
        - Top-level assignment targets (simple ``Name`` nodes)

        Args:
            tree: Parsed AST module node.

        Returns:
            Set of symbol name strings.
        """
        symbols: set[str] = set()

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                symbols.add(node.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    # Use the alias if provided, otherwise the module name.
                    effective = alias.asname if alias.asname else alias.name
                    # Only keep the top-level name (e.g. "os" from "os.path").
                    symbols.add(effective.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    effective = alias.asname if alias.asname else alias.name
                    symbols.add(effective)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        symbols.add(target.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                symbols.add(node.target.id)

        return symbols

    def _check_line_in_bounds(self, line_start: int, line_end: int, total_lines: int) -> bool:
        """Return True when both line numbers fall within the source.

        Args:
            line_start: First line of the finding (1-indexed).
            line_end: Last line of the finding (1-indexed).
            total_lines: Total number of lines in the source file.

        Returns:
            True if both bounds are valid.
        """
        if total_lines == 0:
            return False
        return 1 <= line_start <= total_lines and 1 <= line_end <= total_lines

    def _check_line_maps_to_node(self, line_start: int, tree: ast.Module) -> bool:
        """Return True when ``line_start`` overlaps a meaningful AST node.

        Iterates over all AST nodes that carry line-number information and
        checks whether any meaningful node starts on or before ``line_start``
        and ends on or after it.

        Args:
            line_start: Line number to check (1-indexed).
            tree: Parsed AST module.

        Returns:
            True if a meaningful node covers the line.
        """
        for node in ast.walk(tree):
            node_type = type(node).__name__
            if node_type not in _MEANINGFUL_NODE_TYPES:
                continue
            node_lineno: int | None = getattr(node, "lineno", None)
            node_end_lineno: int | None = getattr(node, "end_lineno", None)
            if node_lineno is None:
                continue
            end = node_end_lineno if node_end_lineno is not None else node_lineno
            if node_lineno <= line_start <= end:
                return True
        return False

    def _check_symbol_exists(self, finding: Finding, symbols_found: set[str]) -> bool:
        """Return True when any identifier from the finding text matches an AST symbol.

        Extracts identifier-like tokens from the finding's ``title`` and
        ``description``, removes stop-words, then checks for overlap with the
        symbols present in the AST.

        Args:
            finding: The finding whose text to examine.
            symbols_found: Set of symbols extracted from the source AST.

        Returns:
            True if at least one referenced identifier is in the AST.
        """
        text = f"{finding.title} {finding.description}"
        candidates = _IDENTIFIER_RE.findall(text)
        meaningful = {tok for tok in candidates if tok.lower() not in _STOPWORDS}

        overlap = meaningful & symbols_found
        if overlap:
            logger.debug(
                "ast_grounding_symbols_matched",
                matched=overlap,
                finding_title=finding.title,
            )
            return True
        return False

    @staticmethod
    def _compute_score(
        line_in_bounds: bool,
        line_maps_to_node: bool,
        symbol_exists: bool,
    ) -> float:
        """Compute a weighted average confidence score.

        Weights:
        - ``line_in_bounds``: 1.0 if True, 0.0 if False
        - ``line_maps_to_node``: 1.0 if True, 0.3 if False
        - ``symbol_exists``: 1.0 if True, 0.1 if False

        Args:
            line_in_bounds: Whether the line range is valid.
            line_maps_to_node: Whether the start line maps to a node.
            symbol_exists: Whether referenced symbols exist in the AST.

        Returns:
            Score in the range [0.0, 1.0].
        """
        w_line_in_bounds = 1.0 if line_in_bounds else 0.0
        w_line_maps = 1.0 if line_maps_to_node else 0.3
        w_symbol = 1.0 if symbol_exists else 0.1
        return (w_line_in_bounds + w_line_maps + w_symbol) / 3.0
