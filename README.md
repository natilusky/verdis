# Verdis

**Continuous Project Intelligence Engine**

[![PyPI version](https://img.shields.io/pypi/v/verdis)](https://pypi.org/project/verdis/)
[![Python versions](https://img.shields.io/pypi/pyversions/verdis)](https://pypi.org/project/verdis/)
[![License](https://img.shields.io/github/license/netanel/Nexus)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/netanel/Nexus/ci.yml?branch=main&label=CI)](https://github.com/netanel/Nexus/actions)

## Overview

Verdis is a local-first AI code analysis tool. It runs Gemma 4 26B MoE via Ollama to provide multi-perspective code review findings. Privacy-first -- your code never leaves your machine.

## Key Features

- **Local-first**: Everything runs on your machine, no cloud required.
- **Multi-agent analysis**: CTO, Security, Performance, and DX advisor perspectives.
- **Structured output**: SARIF, JSON, and Markdown formatters.
- **Hallucination mitigation**: 5-pass validation with consensus voting.
- **Semantic search**: RRF fusion (BM25 + vector) with Jina Reranker.
- **Observable**: structlog + OpenTelemetry tracing.

## Installation

**Prerequisites:**

- Python 3.12+
- [Ollama](https://ollama.ai) with Gemma 4 model pulled
- macOS Apple Silicon recommended (M-series, 24GB+ RAM)

### From a local clone (editable, recommended while pre-release)

```bash
git clone https://github.com/netanel/Nexus.git
cd Nexus
uv tool install --overrides overrides.txt --editable .
verdis doctor
```

The `--overrides overrides.txt` flag is required: `uv tool install` does
not read `[tool.uv] override-dependencies` from `pyproject.toml`, so the
upstream crewai pins on pydantic/click/pydantic-settings need to be
relaxed explicitly. See [`overrides.txt`](overrides.txt) for the
rationale behind each override.

### From PyPI (once published)

```bash
uv tool install verdis
# or
pipx install verdis
```

## Quick Start

```bash
# Initialize project
verdis init

# Run analysis
verdis review .

# View findings
verdis findings --severity high

# Health check
verdis doctor
```

## Architecture

```mermaid
graph TD
    CLI[CLI - Typer] --> Engine[Analysis Engine]
    Engine --> LLM[LLM - Ollama]
    Engine --> Search[Search - RRF Fusion]
    LLM --> Validation[Validation - Outlines + Pydantic]
    Validation --> Output[Output - SARIF / JSON / MD]
    Search --> DB[Database - SQLite + sqlite-vec]
```

## Configuration

Verdis reads project-level settings from `verdis.toml`. Use the CLI to manage configuration:

```bash
# View current configuration
verdis config show

# Set a configuration value
verdis config set llm.model "gemma4:26b"
```

## Development

```bash
git clone https://github.com/netanel/Nexus.git
cd Nexus
uv sync --all-extras
uv run pytest tests/unit
```

Additional development commands:

```bash
uv run ruff check src/       # Lint
uv run ruff format src/      # Format
uv run pyright src/verdis    # Type check
make check                   # Full quality gate
```

## License

Apache 2.0 -- see [LICENSE](LICENSE) for details.
