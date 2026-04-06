# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false
"""Multi-signal confidence scoring for findings.

Aggregates validation signals from AST grounding, evidence matching,
heuristic checks, self-consistency, and consensus into a single
calibrated confidence score using geometric mean.
"""

from __future__ import annotations

import math

import structlog

logger = structlog.get_logger(__name__)

_THRESHOLDS = {"Verified": 0.75, "Likely": 0.55, "Possible": 0.35}


def map_score_to_label(score: float) -> str:
    """Map numeric score to categorical label.

    Args:
        score: A confidence score in [0.0, 1.0].

    Returns:
        One of "Verified", "Likely", "Possible", or "Uncertain".
    """
    if score >= _THRESHOLDS["Verified"]:
        return "Verified"
    if score >= _THRESHOLDS["Likely"]:
        return "Likely"
    if score >= _THRESHOLDS["Possible"]:
        return "Possible"
    return "Uncertain"


class ConfidenceScorer:
    """Aggregates validation signals via geometric mean."""

    def compute(self, signals: dict[str, float]) -> float:
        """Compute a calibrated confidence score from validation signals.

        Args:
            signals: Mapping of signal name to score in [0.0, 1.0].

        Returns:
            Geometric mean of all signal values, clamped to [0.0, 1.0].
        """
        if not signals:
            return 0.0
        values = [max(0.001, min(1.0, v)) for v in signals.values()]
        log_sum = sum(math.log(v) for v in values)
        geo_mean = math.exp(log_sum / len(values))
        score = round(max(0.0, min(1.0, geo_mean)), 4)
        label = map_score_to_label(score)
        logger.debug("confidence_computed", signals=signals, score=score, label=label)
        return score
