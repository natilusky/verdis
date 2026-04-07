# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownArgumentType=false, reportMissingTypeArgument=false
"""Hallucination mitigation pipeline — chains all validation layers.

Orchestrates AST grounding, evidence grounding, heuristic checks, and
confidence scoring into a single pass that updates each finding's
``confidence_score``, ``confidence`` label, and ``validation_signals``.
Findings scoring below ``PipelineConfig.min_confidence`` are filtered out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import structlog

from verdis.models.finding import Finding
from verdis.validation.ast_grounding import ASTGroundingValidator
from verdis.validation.confidence import ConfidenceScorer, map_score_to_label
from verdis.validation.heuristics import HeuristicChecker
from verdis.validation.schema import FindingValidator

if TYPE_CHECKING:
    from pathlib import Path

logger = structlog.get_logger(__name__)


@dataclass
class PipelineConfig:
    """Configuration for the hallucination mitigation pipeline.

    Attributes:
        min_confidence: Minimum composite confidence score required to
            keep a finding.  Findings scoring below this threshold are
            filtered out.  Default 0.25.
        enable_ast_grounding: Enable the AST grounding validation layer.
        enable_heuristics: Enable the heuristic checks layer.
        enable_evidence_grounding: Enable the evidence grounding layer.
    """

    min_confidence: float = 0.25
    enable_ast_grounding: bool = True
    enable_heuristics: bool = True
    enable_evidence_grounding: bool = True


@dataclass
class PipelineMetrics:
    """Runtime metrics collected during a pipeline run.

    Attributes:
        total_input: Number of findings passed to the pipeline.
        total_output: Number of findings that passed the threshold filter.
        rejected_count: Number of findings filtered out.
        layer_scores: Per-layer scores for each finding (key = layer name,
            value = list of scores in input order).
    """

    total_input: int = 0
    total_output: int = 0
    rejected_count: int = 0
    layer_scores: dict[str, list[float]] = field(default_factory=dict[str, list[float]])


class HallucinationPipeline:
    """End-to-end hallucination mitigation pipeline.

    Chains AST grounding → evidence grounding → heuristics → confidence
    scoring → threshold filtering into a single ``validate`` call.

    Example::

        pipeline = HallucinationPipeline(PipelineConfig(min_confidence=0.3))
        kept, metrics = pipeline.validate(findings, source_code, "python")

    Args:
        config: Pipeline configuration.
        project_root: Optional project root for :class:`FindingValidator`.
    """

    def __init__(
        self,
        config: PipelineConfig | None = None,
        project_root: Path | None = None,
    ) -> None:
        self._config = config or PipelineConfig()
        self._ast_validator = ASTGroundingValidator()
        self._heuristic_checker = HeuristicChecker()
        self._schema_validator = FindingValidator(project_root=project_root)
        self._scorer = ConfidenceScorer()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate(
        self,
        findings: list[Finding],
        source_code: str,
        language: str,
    ) -> tuple[list[Finding], PipelineMetrics]:
        """Run all validation layers and return surviving findings with metrics.

        For each finding the pipeline:

        1. Optionally runs :class:`ASTGroundingValidator` and stores the score.
        2. Optionally computes an evidence grounding score (line bounds +
           fuzzy evidence match).
        3. Optionally runs :class:`HeuristicChecker` and stores the score.
        4. Aggregates signals via :class:`ConfidenceScorer` (geometric mean).
        5. Updates ``finding.confidence_score``, ``finding.confidence``, and
           ``finding.validation_signals``.
        6. Keeps the finding only if the composite score >=
           ``PipelineConfig.min_confidence``.

        Args:
            findings: Findings to validate.
            source_code: Full source code for the file the findings refer to.
            language: Programming language of *source_code* (e.g. ``"python"``).

        Returns:
            A tuple of ``(kept_findings, metrics)``.
        """
        metrics = PipelineMetrics(total_input=len(findings))
        metrics.layer_scores = {
            "ast_grounding": [],
            "evidence_grounding": [],
            "heuristics": [],
        }

        if not findings:
            return [], metrics

        kept: list[Finding] = []

        for finding in findings:
            signals: dict[str, float] = {}

            # Layer 1: AST grounding
            if self._config.enable_ast_grounding:
                ast_result = self._ast_validator.validate(finding, source_code, language)
                signals["ast_grounding"] = ast_result.score
                metrics.layer_scores["ast_grounding"].append(ast_result.score)
            else:
                metrics.layer_scores["ast_grounding"].append(1.0)

            # Layer 2: Evidence grounding
            if self._config.enable_evidence_grounding:
                ev_score = self._compute_evidence_score(finding, source_code)
                signals["evidence_grounding"] = ev_score
                metrics.layer_scores["evidence_grounding"].append(ev_score)
            else:
                metrics.layer_scores["evidence_grounding"].append(1.0)

            # Layer 3: Heuristics
            if self._config.enable_heuristics:
                heuristic_result = self._heuristic_checker.check(finding, source_code, language)
                signals["heuristics"] = heuristic_result.score
                metrics.layer_scores["heuristics"].append(heuristic_result.score)
            else:
                metrics.layer_scores["heuristics"].append(1.0)

            # Composite confidence
            composite = self._scorer.compute(signals) if signals else 0.5

            # Update the finding in-place via model_validate
            updated_data = finding.model_dump()
            updated_data["confidence_score"] = composite
            updated_data["confidence"] = map_score_to_label(composite)
            updated_data["validation_signals"] = {**finding.validation_signals, **signals}
            updated_finding = Finding.model_validate(updated_data)

            logger.debug(
                "pipeline_finding_scored",
                title=finding.title,
                composite=composite,
                signals=signals,
            )

            if composite >= self._config.min_confidence:
                kept.append(updated_finding)
            else:
                logger.info(
                    "pipeline_finding_rejected",
                    title=finding.title,
                    composite=composite,
                    threshold=self._config.min_confidence,
                )
                metrics.rejected_count += 1

        metrics.total_output = len(kept)
        return kept, metrics

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _compute_evidence_score(self, finding: Finding, source_code: str) -> float:
        """Compute an evidence grounding score for a single finding.

        Checks line bounds and evidence snippet presence in the source.

        Score breakdown:

        - Line out of bounds: score multiplied by 0.2.
        - Evidence exact match: 1.0.
        - Evidence normalised match: 0.9.
        - Evidence missing from source: 0.4.
        - No evidence supplied: 1.0 (neutral — not penalised).

        Args:
            finding: Finding to check.
            source_code: Full source code text.

        Returns:
            Evidence grounding score in [0.0, 1.0].
        """
        score = 1.0
        source_lines = source_code.splitlines()
        total_lines = len(source_lines)

        # Line bounds check
        if total_lines > 0:
            in_bounds = (
                1 <= finding.line_start <= total_lines and 1 <= finding.line_end <= total_lines
            )
        else:
            in_bounds = False

        if not in_bounds:
            score *= 0.2

        # Evidence presence check
        evidence = finding.evidence
        if not evidence or not evidence.strip():
            # No evidence — treat as neutral, do not penalise
            return score

        # Exact match
        if evidence in source_code:
            return score * 1.0

        # Normalised (whitespace-collapsed) match
        def _norm(text: str) -> str:
            return re.sub(r"\s+", " ", text.strip())

        if _norm(evidence) in _norm(source_code):
            return score * 0.9

        # No match found
        return score * 0.4
