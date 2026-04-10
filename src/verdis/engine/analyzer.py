# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
"""Analysis engine orchestrating the full code review pipeline.

The AnalysisEngine coordinates search context retrieval, LLM inference,
validation, and persistence across one or more source files.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.db.repos.session_repo import SessionRepository
    from verdis.db.repos.sqlite_store import SQLiteFindingsStore
    from verdis.engine.prompts import PromptBuilder
    from verdis.llm.inference import InferenceEngine
    from verdis.models.finding import Finding
    from verdis.search.models import SearchResult
    from verdis.search.pipeline import SearchPipeline
    from verdis.validation.schema import FindingValidator

logger = structlog.get_logger(__name__)


@dataclass
class AnalysisResult:
    """Result from analyzing a single file.

    Contains findings, validation errors, and performance metrics
    for a single source file analysis.
    """

    file_path: str
    findings: list[Finding] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)
    tokens_per_second: float = 0.0
    duration_seconds: float = 0.0
    model_used: str = ""


@dataclass
class AnalysisReport:
    """Complete analysis report across all files.

    Aggregates results from multiple file analyses with summary
    statistics and error tracking.
    """

    results: list[AnalysisResult] = field(default_factory=list)
    total_findings: int = 0
    total_errors: int = 0
    duration_seconds: float = 0.0
    files_analyzed: int = 0


class AnalysisEngine:
    """Orchestrates the full analysis pipeline.

    Coordinates context retrieval, LLM inference, validation,
    and optional persistence for code analysis tasks.
    """

    def __init__(
        self,
        inference_engine: InferenceEngine,
        prompt_builder: PromptBuilder,
        validator: FindingValidator,
        search_pipeline: SearchPipeline | None = None,
        findings_store: SQLiteFindingsStore | None = None,
        session_repo: SessionRepository | None = None,
        max_concurrency: int = 1,
    ) -> None:
        """Initialize the analysis engine.

        Args:
            inference_engine: LLM inference interface.
            prompt_builder: Prompt construction interface.
            validator: Finding validation interface.
            search_pipeline: Optional context retrieval (BM25 + vector).
            findings_store: Optional database storage for findings.
            session_repo: Optional session tracking.
            max_concurrency: Maximum concurrent file analyses (default 1).
                Higher values improve throughput but require more resources.
        """
        self.inference_engine = inference_engine
        self.prompt_builder = prompt_builder
        self.validator = validator
        self.search_pipeline = search_pipeline
        self.findings_store = findings_store
        self.session_repo = session_repo
        self._semaphore = asyncio.Semaphore(max_concurrency)

    async def analyze_file(
        self,
        file_path: str,
        code: str,
        language: str,
        *,
        template: str | None = None,
        model: str | None = None,
        timeout: float = 300.0,
    ) -> AnalysisResult:
        """Analyze a single file through the full pipeline.

        Orchestrates: context retrieval → prompt building →
        LLM inference → validation → result assembly.

        Args:
            file_path: Path of the source file.
            code: Source code to analyze.
            language: Programming language (python, go, rust, etc.).
            template: Prompt template (uses default if None).
            model: Model to use (auto-detects if None).
            timeout: Request timeout in seconds.

        Returns:
            AnalysisResult with findings, errors, and metrics.
        """
        start_time = time.monotonic()
        result = AnalysisResult(file_path=file_path)

        try:
            # 1. Retrieve search context if available
            search_context: list[SearchResult] | None = None
            if self.search_pipeline is not None:
                try:
                    search_context = await self._get_search_context(file_path, code)
                except Exception as e:
                    logger.debug(
                        "search_context_retrieval_failed",
                        file=file_path,
                        error=str(e),
                    )

            # 2. Build analysis prompt
            try:
                prompt = self.prompt_builder.build_analysis_prompt(
                    code=code,
                    file_path=file_path,
                    language=language,
                    template=template,
                    search_context=search_context,
                )
            except Exception as e:
                msg = f"Prompt building failed: {e}"
                logger.error("prompt_build_error", file=file_path, error=str(e))
                result.validation_errors.append(msg)
                result.duration_seconds = time.monotonic() - start_time
                return result

            # 3. Call LLM for analysis
            try:
                response = await self.inference_engine.analyze(
                    prompt,
                    model=model,
                    timeout=timeout,
                )
                # Use getattr for safe access in case model attr doesn't exist
                result.model_used = getattr(response, "model", "")
                result.tokens_per_second = response.tokens_per_second
            except Exception as e:
                msg = f"LLM inference failed: {e}"
                logger.error(
                    "llm_inference_error",
                    file=file_path,
                    error=str(e),
                )
                result.validation_errors.append(msg)
                result.duration_seconds = time.monotonic() - start_time
                return result

            # 4. Validate findings (two-stage: JSON parse + Pydantic)
            try:
                findings, val_errors = self.validator.validate_findings(
                    raw_json=response.response,
                    source_code=code,
                    file_path=file_path,
                )
                result.findings = findings
                result.validation_errors.extend(str(e) for e in val_errors)
            except Exception as e:
                msg = f"Validation failed: {e}"
                logger.error(
                    "validation_error",
                    file=file_path,
                    error=str(e),
                )
                result.validation_errors.append(msg)

            logger.info(
                "file_analysis_complete",
                file=Path(file_path).name,
                findings=len(result.findings),
                errors=len(result.validation_errors),
                tokens_per_sec=round(result.tokens_per_second, 1),
            )

        finally:
            result.duration_seconds = time.monotonic() - start_time

        return result

    async def analyze_project(
        self,
        path: Path,
        *,
        model: str | None = None,
        template: str | None = None,
        timeout: float = 300.0,
        max_files: int | None = None,
    ) -> AnalysisReport:
        """Analyze all supported files in a project directory.

        Respects the max_concurrency setting from __init__ to limit
        concurrent file analyses. Aggregates results across all files.

        Args:
            path: Project directory path.
            model: Model to use for all files.
            template: Prompt template for all files.
            timeout: Per-file timeout in seconds.
            max_files: Maximum files to analyze (None = all).

        Returns:
            AnalysisReport with aggregated results.
        """
        from verdis.utils.file_handler import detect_language, read_directory

        start_time = time.monotonic()
        report = AnalysisReport()

        # Read all supported files from directory
        try:
            files = read_directory(path)
        except Exception as e:
            logger.error(
                "directory_read_failed",
                path=str(path),
                error=str(e),
            )
            report.duration_seconds = time.monotonic() - start_time
            return report

        if not files:
            logger.info("no_files_found", path=str(path))
            report.duration_seconds = time.monotonic() - start_time
            return report

        # Limit files if requested
        if max_files is not None:
            files = files[:max_files]

        # Analyze files with concurrency limit
        async def analyze_with_semaphore(
            file_path: str,
            code: str,
        ) -> None:
            async with self._semaphore:
                try:
                    language = detect_language(file_path)
                    result = await self.analyze_file(
                        file_path=file_path,
                        code=code,
                        language=language,
                        template=template,
                        model=model,
                        timeout=timeout,
                    )
                    report.results.append(result)
                    report.total_findings += len(result.findings)
                    report.total_errors += len(result.validation_errors)
                except Exception as e:
                    logger.error(
                        "file_analysis_failed",
                        file=file_path,
                        error=str(e),
                        exc_info=True,
                    )
                    # Create error result for tracking
                    error_result = AnalysisResult(
                        file_path=file_path,
                        validation_errors=[f"Unexpected error: {e}"],
                    )
                    report.results.append(error_result)
                    report.total_errors += 1

        # Create tasks for all files
        tasks = [analyze_with_semaphore(file_path, code) for file_path, code in files]
        await asyncio.gather(*tasks)

        # Deduplicate findings across all files
        from verdis.engine.dedup import deduplicate

        all_findings = [f for r in report.results for f in r.findings]
        if all_findings:
            deduped = deduplicate(all_findings)
            removed = len(all_findings) - len(deduped)
            if removed:
                # Rebuild per-file finding lists from deduped set
                deduped_ids = {f.id for f in deduped}
                for r in report.results:
                    r.findings = [f for f in r.findings if f.id in deduped_ids]
                report.total_findings = sum(len(r.findings) for r in report.results)
                logger.info("project_dedup_complete", removed=removed)

        report.files_analyzed = len(report.results)
        report.duration_seconds = time.monotonic() - start_time

        logger.info(
            "project_analysis_complete",
            path=str(path),
            files=report.files_analyzed,
            findings=report.total_findings,
            errors=report.total_errors,
            duration_sec=round(report.duration_seconds, 1),
        )

        return report

    async def _get_search_context(
        self,
        file_path: str,
        code: str,
    ) -> list[SearchResult]:
        """Retrieve related code context via search pipeline.

        Uses file name and initial code snippet as query to find
        related files/chunks for inclusion in the analysis prompt.

        Args:
            file_path: Path of the file being analyzed.
            code: Source code (first 200 chars used for query).

        Returns:
            List of SearchResult objects (empty if unavailable).
        """
        if self.search_pipeline is None:
            return []

        try:
            # Build query from file name + code prefix
            file_name = Path(file_path).name
            code_prefix = code[:200] if code else ""
            query = f"{file_name} {code_prefix}"

            # Execute search
            context_results = await self.search_pipeline.search(
                query,
                limit=3,
            )

            if not context_results:
                return []

            # Exclude results from the current file
            return [r for r in context_results if r.file_path != file_path]

        except (TimeoutError, ConnectionError) as e:
            # Expected errors during search - log at DEBUG
            logger.debug(
                "search_context_timeout_or_connection",
                file=file_path,
                error=str(e),
            )
            return []
        except MemoryError as e:
            # Fatal error - re-raise
            logger.error("search_context_memory_error", file=file_path, error=str(e))
            raise
        except Exception as e:
            # Unexpected exceptions - log at WARNING
            logger.warning(
                "search_context_unexpected_error",
                file=file_path,
                error=str(e),
            )
            return []

    async def _persist_findings(
        self,
        project_id: str,
        session_id: str,
        findings: list[Finding],
    ) -> int:
        """Save findings to database (if store available).

        Converts Finding objects to database format and saves,
        handling duplicates via fingerprinting.

        Args:
            project_id: Database project ID.
            session_id: Database session ID.
            findings: List of Finding objects to save.

        Returns:
            Number of newly saved findings (duplicates excluded).
        """
        if self.findings_store is None or not findings:
            return 0

        try:
            # Convert to database format
            finding_dicts = [
                {
                    "file_path": f.file_path,
                    "rule_id": f.rule_id,
                    "severity": f.severity,
                    "confidence": f.confidence,
                    "title": f.title,
                    "description": f.description,
                    "evidence": f.evidence,
                    "suggestion": f.suggestion,
                    "agent_name": f.agent_name,
                    "line_start": f.line_start,
                    "line_end": f.line_end,
                    "fingerprint": f.fingerprint(),
                    "code_snippet": f.evidence,
                }
                for f in findings
            ]

            saved = await self.findings_store.save_findings(
                project_id,
                session_id,
                finding_dicts,
            )

            logger.info(
                "findings_persisted",
                project_id=project_id,
                session_id=session_id,
                saved=saved,
                total=len(findings),
            )

            return saved

        except Exception as e:
            logger.error(
                "findings_persistence_failed",
                project_id=project_id,
                error=str(e),
            )
            return 0
