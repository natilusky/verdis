"""Three-pass finding deduplication pipeline stage.

Pass 1: Exact fingerprint match — SHA256(rule_id + path + snippet)
Pass 2: Moved code detection — group by content hash, keep canonical
Pass 3: Semantic similarity — embedding comparison with tunable threshold

Each pass is composable and independently testable.
"""

from __future__ import annotations

import hashlib
import math
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from verdis.models.finding import Finding

logger = structlog.get_logger(__name__)

DEFAULT_SIMILARITY_THRESHOLD = 0.90


def _fingerprint_key(finding: Finding) -> str:
    """Generate exact-match fingerprint from rule_id + path + snippet."""
    content = f"{finding.rule_id}:{finding.file_path}:{finding.evidence}"
    return hashlib.sha256(content.encode()).hexdigest()


def _content_hash(finding: Finding) -> str:
    """Generate content hash for moved-code detection.

    Groups findings by their semantic content regardless of file location.
    """
    content = f"{finding.rule_id}:{finding.title}:{finding.description}"
    return hashlib.sha256(content.encode()).hexdigest()[:16]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors.

    Returns 0.0 for zero vectors to avoid division by zero.
    """
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def dedup_exact(findings: list[Finding]) -> list[Finding]:
    """Pass 1: Remove exact fingerprint duplicates.

    Keeps the first occurrence of each fingerprint.
    """
    seen: set[str] = set()
    unique: list[Finding] = []
    for f in findings:
        key = _fingerprint_key(f)
        if key not in seen:
            seen.add(key)
            unique.append(f)
    removed = len(findings) - len(unique)
    if removed:
        logger.info("dedup_exact", removed=removed, remaining=len(unique))
    return unique


def dedup_moved_code(findings: list[Finding]) -> list[Finding]:
    """Pass 2: Remove findings for moved code.

    Groups findings by content hash (rule + title + description).
    For each group with multiple entries across different files,
    keeps only the canonical (first seen) occurrence.
    """
    seen: dict[str, Finding] = {}
    for f in findings:
        key = _content_hash(f)
        if key not in seen:
            seen[key] = f
    result = list(seen.values())
    removed = len(findings) - len(result)
    if removed:
        logger.info("dedup_moved_code", removed=removed, remaining=len(result))
    return result


def dedup_semantic(
    findings: list[Finding],
    embeddings: dict[str, list[float]] | None = None,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> list[Finding]:
    """Pass 3: Remove semantically similar findings via embedding comparison.

    Requires pre-computed embeddings keyed by finding ID. If embeddings
    are not available, returns findings unchanged.

    Args:
        findings: Input findings (already past pass 1 and 2).
        embeddings: Dict mapping finding.id → embedding vector.
        threshold: Cosine similarity threshold (default 0.90).

    Returns:
        Deduplicated findings with semantic near-duplicates removed.
    """
    if not embeddings or len(findings) <= 1:
        return findings

    unique: list[Finding] = []
    unique_embeddings: list[list[float]] = []

    for f in findings:
        emb = embeddings.get(f.id)
        if emb is None:
            # No embedding — keep the finding
            unique.append(f)
            continue

        is_duplicate = False
        for existing_emb in unique_embeddings:
            sim = _cosine_similarity(emb, existing_emb)
            if sim >= threshold:
                is_duplicate = True
                break

        if not is_duplicate:
            unique.append(f)
            unique_embeddings.append(emb)

    removed = len(findings) - len(unique)
    if removed:
        logger.info(
            "dedup_semantic",
            removed=removed,
            remaining=len(unique),
            threshold=threshold,
        )
    return unique


def deduplicate(
    findings: list[Finding],
    embeddings: dict[str, list[float]] | None = None,
    similarity_threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> list[Finding]:
    """Run the full three-pass deduplication pipeline.

    Pass 1: Exact fingerprint match
    Pass 2: Moved code detection
    Pass 3: Semantic similarity (if embeddings provided)

    This function is idempotent: deduplicate(deduplicate(x)) == deduplicate(x).

    Args:
        findings: Raw findings to deduplicate.
        embeddings: Optional dict mapping finding.id → embedding vector.
        similarity_threshold: Cosine similarity threshold for pass 3.

    Returns:
        Deduplicated findings list.
    """
    if not findings:
        return []

    result = dedup_exact(findings)
    result = dedup_moved_code(result)
    return dedup_semantic(result, embeddings, similarity_threshold)
