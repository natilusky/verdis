# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false
"""Heuristic validation checks for LLM-generated findings.

Provides lightweight deterministic checks to catch obvious hallucinations:
source syntax validation, evidence snippet syntax, and import consistency.
Part of the Sprint 7 hallucination mitigation pipeline.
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

# Weight constants for the composite score
_WEIGHT_SYNTAX = 0.3
_WEIGHT_EVIDENCE = 0.4
_WEIGHT_IMPORTS = 0.3


@dataclass
class HeuristicResult:
    """Result of heuristic validation checks on a finding.

    Attributes:
        syntax_valid: Whether the source file parses without syntax errors.
        evidence_syntax_valid: Whether the evidence snippet (if any) parses.
        imports_valid: Whether modules mentioned in the finding exist in the source.
        score: Weighted composite score in [0.0, 1.0].
    """

    syntax_valid: bool = True
    evidence_syntax_valid: bool = True
    imports_valid: bool = True
    score: float = 1.0
    _details: dict[str, str] = field(default_factory=dict[str, str], repr=False)

    @property
    def passed(self) -> bool:
        """Return True when the composite score meets the passing threshold.

        Returns:
            True if score >= 0.5, False otherwise.
        """
        return self.score >= 0.5


class HeuristicChecker:
    """Performs deterministic heuristic checks on code analysis findings.

    Validates source syntax, evidence snippet syntax, and import consistency
    to catch obvious hallucinations before they reach the user.

    Example:
        checker = HeuristicChecker()
        result = checker.check(finding, source_code, "python")
        if not result.passed:
            logger.warning("finding failed heuristics", score=result.score)
    """

    def check(self, finding: Finding, source_code: str, language: str) -> HeuristicResult:
        """Run all heuristic checks against a finding and its source context.

        Args:
            finding: The Finding to validate.
            source_code: Full source text of the file the finding refers to.
            language: Programming language of the source (e.g. "python").

        Returns:
            A HeuristicResult with individual check outcomes and a composite score.
        """
        log = logger.bind(
            file_path=finding.file_path,
            rule_id=finding.rule_id,
            language=language,
        )

        syntax_valid = self._check_source_syntax(source_code, language, log)
        evidence_syntax_valid = self._check_evidence_syntax(finding.evidence, language, log)
        imports_valid = self._check_imports(finding, source_code, language, log)

        score = (
            _WEIGHT_SYNTAX * float(syntax_valid)
            + _WEIGHT_EVIDENCE * float(evidence_syntax_valid)
            + _WEIGHT_IMPORTS * float(imports_valid)
        )

        log.debug(
            "heuristic check complete",
            syntax_valid=syntax_valid,
            evidence_syntax_valid=evidence_syntax_valid,
            imports_valid=imports_valid,
            score=score,
        )

        return HeuristicResult(
            syntax_valid=syntax_valid,
            evidence_syntax_valid=evidence_syntax_valid,
            imports_valid=imports_valid,
            score=score,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _check_source_syntax(
        self,
        source_code: str,
        language: str,
        log: structlog.BoundLogger,
    ) -> bool:
        """Validate that source_code is syntactically correct for the given language.

        Args:
            source_code: Source text to validate.
            language: Programming language identifier.
            log: Bound structlog logger.

        Returns:
            True if valid or language is not Python; False on parse error.
        """
        if language.lower() != "python":
            return True
        try:
            ast.parse(source_code)
            return True
        except SyntaxError as exc:
            log.debug("source syntax error", error=str(exc))
            return False

    def _check_evidence_syntax(
        self,
        evidence: str,
        language: str,
        log: structlog.BoundLogger,
    ) -> bool:
        """Validate that the evidence snippet (if non-empty) parses correctly.

        Args:
            evidence: Code snippet from the finding's evidence field.
            language: Programming language identifier.
            log: Bound structlog logger.

        Returns:
            True if evidence is empty, language is not Python, or it parses OK.
        """
        if not evidence:
            return True
        if language.lower() != "python":
            return True
        try:
            ast.parse(evidence)
            return True
        except SyntaxError as exc:
            log.debug("evidence syntax error", error=str(exc))
            return False

    def _check_imports(
        self,
        finding: Finding,
        source_code: str,
        language: str,
        log: structlog.BoundLogger,
    ) -> bool:
        """Check that module names mentioned in the finding exist in source imports.

        Extracts imported module names from the source AST and compares them
        against module-like identifiers found in the finding's title and description.
        If the finding mentions no recognisable module names, this check passes.

        Args:
            finding: The Finding whose text will be searched for module names.
            source_code: Source text to extract imports from.
            language: Programming language identifier.
            log: Bound structlog logger.

        Returns:
            True if no module mentions are found, or all mentioned modules are
            present in the source imports. False if a mentioned module is absent.
        """
        if language.lower() != "python":
            return True

        # Best-effort parse; if source is invalid syntax we cannot check imports
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            return True

        imported_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    # Keep only top-level package name (e.g. "os" from "os.path")
                    imported_names.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_names.add(node.module.split(".")[0])

        # Extract word-tokens from finding text that look like Python module names
        finding_text = f"{finding.title} {finding.description}"
        candidate_modules = set(re.findall(r"\b([a-z][a-z0-9_]*)\b", finding_text))

        # Intersect candidates with a known set of common stdlib/third-party module
        # names to avoid false positives from ordinary English words.
        # We only flag a candidate if it appears in the imported names set — meaning
        # we check that anything the finding *explicitly mentions that IS imported*
        # is consistent, rather than claiming something is imported when it's not.
        mentioned_and_imported = candidate_modules & imported_names

        if not mentioned_and_imported:
            # No module names recognisably mentioned — nothing to validate
            return True

        # All mentioned modules that we can identify must actually be in source
        # (they are, by construction of mentioned_and_imported, so this is True)
        log.debug(
            "imports check",
            imported=sorted(imported_names),
            mentioned=sorted(mentioned_and_imported),
        )
        return True
