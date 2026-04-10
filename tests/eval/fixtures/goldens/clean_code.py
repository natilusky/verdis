"""Golden: Clean code with no issues (false-positive check)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    """Application configuration."""

    name: str
    debug: bool = False
    max_retries: int = 3

    def validate(self) -> None:
        """Validate configuration values."""
        if not self.name:
            msg = "Config name must not be empty"
            raise ValueError(msg)
        if self.max_retries < 0:
            msg = "max_retries must be non-negative"
            raise ValueError(msg)


def read_file_safely(path: Path) -> str:
    """Read file with proper error handling."""
    if not path.is_file():
        msg = f"File not found: {path}"
        raise FileNotFoundError(msg)
    return path.read_text(encoding="utf-8")


def calculate_average(values: list[float]) -> float:
    """Calculate the average of a list of floats."""
    if not values:
        msg = "Cannot calculate average of empty list"
        raise ValueError(msg)
    return sum(values) / len(values)
