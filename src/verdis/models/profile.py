"""Project profile model for verdis init.

Captures metadata about a project: languages, file counts,
dependencies, and frameworks detected.
"""

from __future__ import annotations

import json as json_mod
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from pydantic import BaseModel, Field

logger = structlog.get_logger(__name__)


class ProjectProfile(BaseModel):
    """Metadata profile of a scanned project."""

    name: str
    path: str
    languages: dict[str, int] = Field(default_factory=dict)
    file_count: int = 0
    total_lines: int = 0
    dependencies: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))

    @classmethod
    def from_directory(cls, path: str | Path) -> ProjectProfile:
        """Scan a directory and build a project profile.

        Args:
            path: Root directory of the project.

        Returns:
            ProjectProfile with detected metadata.
        """
        root = Path(path).resolve()
        if not root.is_dir():
            msg = f"Not a directory: {root}"
            raise NotADirectoryError(msg)

        languages: dict[str, int] = {}
        file_count = 0
        total_lines = 0

        ext_to_lang = {
            ".py": "Python",
            ".js": "JavaScript",
            ".ts": "TypeScript",
            ".jsx": "React JSX",
            ".tsx": "React TSX",
            ".java": "Java",
            ".go": "Go",
            ".rs": "Rust",
            ".rb": "Ruby",
            ".php": "PHP",
            ".c": "C",
            ".cpp": "C++",
            ".cs": "C#",
            ".swift": "Swift",
            ".kt": "Kotlin",
            ".html": "HTML",
            ".css": "CSS",
            ".sql": "SQL",
            ".sh": "Shell",
            ".yml": "YAML",
            ".yaml": "YAML",
            ".toml": "TOML",
            ".json": "JSON",
            ".md": "Markdown",
        }

        skip_dirs = {
            ".git",
            ".venv",
            "venv",
            "node_modules",
            "__pycache__",
            ".pytest_cache",
            ".ruff_cache",
            "dist",
            "build",
            ".eggs",
            ".mypy_cache",
            ".pyright",
        }

        for file_path in root.rglob("*"):
            if any(part in skip_dirs for part in file_path.parts):
                continue
            if not file_path.is_file():
                continue

            ext = file_path.suffix.lower()
            lang = ext_to_lang.get(ext)
            if lang:
                languages[lang] = languages.get(lang, 0) + 1
                file_count += 1
                try:
                    total_lines += sum(1 for _ in file_path.open(encoding="utf-8", errors="ignore"))
                except (OSError, UnicodeDecodeError):
                    logger.debug(
                        "file_line_count_failed",
                        path=str(file_path),
                    )

        deps = cls._detect_dependencies(root)
        frameworks = cls._detect_frameworks(root, deps)

        return cls(
            name=root.name,
            path=str(root),
            languages=dict(sorted(languages.items(), key=lambda x: -x[1])),
            file_count=file_count,
            total_lines=total_lines,
            dependencies=deps,
            frameworks=frameworks,
        )

    @staticmethod
    def _detect_dependencies(root: Path) -> list[str]:
        """Detect project dependencies from manifest files.

        Args:
            root: Project root directory.

        Returns:
            Sorted, deduplicated list of package names.
        """
        deps: list[str] = []

        # Python
        for req_file in ["requirements.txt", "requirements-dev.txt"]:
            req_path = root / req_file
            if req_path.exists():
                for line in req_path.read_text(errors="ignore").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        pkg = line.split("==")[0].split(">=")[0].split("<=")[0].strip()
                        if pkg:
                            deps.append(pkg)

        # pyproject.toml dependencies
        pyproject = root / "pyproject.toml"
        if pyproject.exists():
            try:
                import tomli

                data = tomli.loads(pyproject.read_text(errors="ignore"))
                project_deps = data.get("project", {}).get("dependencies", [])
                for dep in project_deps:
                    pkg = dep.split(">=")[0].split("==")[0].split("[")[0].strip()
                    if pkg and pkg not in deps:
                        deps.append(pkg)
            except Exception as e:
                logger.debug(
                    "pyproject_parse_failed",
                    path=str(pyproject),
                    error=str(e),
                )

        # Node.js
        pkg_json = root / "package.json"
        if pkg_json.exists():
            try:
                data = json_mod.loads(pkg_json.read_text(errors="ignore"))
                for section in ["dependencies", "devDependencies"]:
                    for pkg in data.get(section, {}):
                        if pkg not in deps:
                            deps.append(pkg)
            except Exception as e:
                logger.debug(
                    "package_json_parse_failed",
                    path=str(pkg_json),
                    error=str(e),
                )

        return sorted(set(deps))

    @staticmethod
    def _detect_frameworks(root: Path, deps: list[str]) -> list[str]:
        """Detect frameworks from dependencies.

        Args:
            root: Project root directory (unused, reserved for future file-based detection).
            deps: List of detected dependency names.

        Returns:
            Sorted list of detected framework names.
        """
        framework_map: dict[str, str] = {
            "django": "Django",
            "flask": "Flask",
            "fastapi": "FastAPI",
            "typer": "Typer",
            "react": "React",
            "next": "Next.js",
            "vue": "Vue.js",
            "express": "Express",
            "sqlalchemy": "SQLAlchemy",
            "crewai": "CrewAI",
            "langchain": "LangChain",
            "pytest": "pytest",
            "pydantic": "Pydantic",
        }

        frameworks: list[str] = []
        dep_lower = {d.lower() for d in deps}

        for key, name in framework_map.items():
            if key in dep_lower:
                frameworks.append(name)

        return sorted(frameworks)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return self.model_dump(mode="json")
