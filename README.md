# Verdis

**Local-first AI code analysis engine powered by Gemma 4**

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://python.org)

## What It Does

Verdis scans your codebase using a local LLM (Gemma 4 26B MoE via Ollama) and provides multi-perspective code review findings. Everything runs on your machine — your code never leaves your computer.

- **Privacy-first**: Zero cloud dependency. No telemetry by default.
- **Multi-agent analysis**: CTO, SecOps, and QA perspectives on your code.
- **Idle-time scanning**: Analyzes your codebase when your Mac is idle.
- **Hallucination mitigation**: 6-layer validation pipeline ensures accurate findings.

## Quick Start

```bash
# Install
pip install verdis

# Initialize on a project
verdis init /path/to/your/project

# Run analysis
verdis review
```

## Requirements

- macOS Apple Silicon (M1/M2/M3/M4) with 24GB+ RAM
- Python 3.12+
- [Ollama](https://ollama.ai) installed

## Development

```bash
git clone https://github.com/YOUR_USERNAME/verdis.git
cd verdis
bash scripts/setup.sh
make check
```

## License

Apache 2.0 — see [LICENSE](LICENSE) for details.
