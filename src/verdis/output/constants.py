"""Shared display constants for Verdis output formatting."""

from __future__ import annotations

# Severity display order — single source of truth
SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]

SEVERITY_COLORS: dict[str, str] = {
    "CRITICAL": "bold red",
    "HIGH": "red",
    "MEDIUM": "yellow",
    "LOW": "blue",
    "INFO": "dim",
}

CONFIDENCE_BADGES: dict[str, str] = {
    "Verified": "[green]Verified[/green]",
    "Likely": "[yellow]Likely[/yellow]",
    "Possible": "[dim yellow]Possible[/dim yellow]",
    "Uncertain": "[dim]Uncertain[/dim]",
}

STATUS_COLORS: dict[str, str] = {
    "COMPLETED": "green",
    "FAILED": "red",
    "IN_PROGRESS": "yellow",
}
