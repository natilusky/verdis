"""Shared constants for the Verdis database layer.

Centralizes magic strings and configurable values to avoid duplication.
"""

from __future__ import annotations

# Deduplication window: findings with the same fingerprint within this
# many days of each other are considered duplicates.
DEDUP_WINDOW_DAYS: int = 7

# Default values used across repos when LLM output omits a field.
DEFAULT_AGENT_NAME: str = "unknown"
DEFAULT_LANGUAGE: str = "unknown"
DEFAULT_FILE_PATH: str = "unknown"
DEFAULT_RULE_ID: str = "GEN001"

# Maximum size (in bytes) for JSON content stored in memory tables.
MAX_MEMORY_SIZE: int = 1_000_000
