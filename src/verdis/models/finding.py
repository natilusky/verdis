"""Finding model for code analysis results.

Each Finding represents a single issue, pattern, or observation
discovered during LLM-powered code analysis.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


class Finding(BaseModel):
    """A single code analysis finding.

    Represents an issue, pattern, or observation discovered
    by an analysis agent. Validated with strict enums for
    severity and confidence to prevent hallucinated values.
    """

    id: str = Field(default_factory=lambda: str(uuid4()))
    file_path: str = Field(min_length=1)
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    confidence: Literal["Verified", "Likely", "Possible", "Uncertain"]
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    evidence: str = Field(default="")
    suggestion: str = Field(default="")
    rule_id: str = Field(default="GEN001", pattern=r"^[A-Za-z]{2,5}\d{3}$")
    agent_name: str = Field(default="CTO Advisor")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)
    agents_found_by: list[str] = Field(default_factory=list)
    consensus: bool = Field(default=False)
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    validation_signals: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_line_range(self) -> Finding:
        """Ensure line_start <= line_end."""
        if self.line_start > self.line_end:
            msg = f"line_start ({self.line_start}) must be <= " f"line_end ({self.line_end})"
            raise ValueError(msg)
        return self

    @field_validator("rule_id")
    @classmethod
    def validate_rule_id(cls, v: str) -> str:
        """Normalize rule_id to uppercase."""
        return v.upper()

    def fingerprint(self) -> str:
        """Generate a SHA256 fingerprint for deduplication.

        Based on file_path, line range, rule_id, and title
        to identify the same finding across runs.
        """
        content = f"{self.file_path}:{self.line_start}-{self.line_end}:{self.rule_id}:{self.title}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON output."""
        return self.model_dump(mode="json")
