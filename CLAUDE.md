# Verdis - Continuous Project Intelligence Engine

## Project Overview
Verdis is a local-first AI code analysis tool. It runs Gemma 4 26B MoE via Ollama
to provide multi-perspective code review findings. Built for personal use on macOS
Apple Silicon (M-series, 24GB+ RAM). Privacy-first: zero cloud dependency by default.

## Tech Stack
- **Language**: Python 3.12+ (uv for dependency management)
- **CLI**: Typer 0.12+ with Rich for display
- **LLM**: Gemma 4 26B MoE (primary) + Qwen 3.6 (fallback) via Ollama
- **Database**: SQLite 3.46+ with WAL mode, sqlite-vec, FTS5
- **ORM**: SQLAlchemy 2.0 async + Alembic migrations (render_as_batch=True)
- **Agents**: CrewAI v1.10.1 + LangGraph
- **Search**: RRF fusion (BM25 + vector) + Jina Reranker v3
- **Embeddings**: Nomic Embed Code (768d)
- **Validation**: Pydantic AI + Outlines (constrained decoding)
- **Desktop**: PyWebView + FastAPI (Sprint 8)
- **Resilience**: Tenacity retry + PyBreaker circuit breaker
- **Observability**: structlog + OpenTelemetry + Jaeger (local)
- **Type Checking**: Pyright (strict mode)
- **Config**: TOML + Pydantic Settings v2

## Commands
- `uv run pytest` — run all tests
- `uv run pytest tests/unit` — unit tests only
- `uv run pytest tests/eval` — LLM evaluation tests
- `uv run ruff check src/` — lint
- `uv run ruff format src/` — format
- `uv run pyright src/verdis` — type check
- `uv run verdis review <path>` — run analysis (dogfooding)
- `uv run verdis doctor` — health checks
- `uv run alembic upgrade head` — apply DB migrations
- `make check` — format + lint + test (full quality gate)
- `make doctor` — verify all tools installed

## Code Style
- Line length: 100 characters
- Type hints required on all public functions
- Google-style docstrings
- Async-first: use async/await for I/O operations
- Ruff rules: E, W, F, I, UP, B, SIM, TCH, S (security), PERF (performance)
- No wildcard imports, no mutable default arguments
- Use `from __future__ import annotations` for forward references

## Architecture
```
CLI (Typer) → Engine → LLM (Ollama) → Validation (Outlines + Pydantic AI)
                ↓                              ↓
            Search (RRF)              Output (SARIF, JSON, MD)
                ↓
         Database (SQLite + sqlite-vec)
```

## Module Map
- `src/verdis/cli/` — Typer CLI commands (review, init, doctor, findings, config)
- `src/verdis/engine/` — AnalysisEngine orchestrating the full pipeline
- `src/verdis/llm/` — OllamaClient, InferenceEngine, model management
- `src/verdis/db/` — SQLAlchemy models, repository pattern, migrations
- `src/verdis/search/` — BM25, vector search, RRF fusion, CodeIndexer
- `src/verdis/models/` — Pydantic data models (Finding, ProjectProfile, etc.)
- `src/verdis/validation/` — Outlines constrained decoding, Pydantic AI validation
- `src/verdis/output/` — Terminal (Rich), JSON, Markdown, SARIF formatters
- `src/verdis/config/` — TOML loading, Pydantic Settings, defaults
- `src/verdis/utils/` — File handling, hashing, helpers

## Key Design Principles
1. **Local-first**: Everything runs on the user's machine. No cloud required.
2. **Privacy**: Code never leaves the machine. No telemetry by default.
3. **Resilient**: Graceful degradation when Ollama is unavailable.
4. **Structured output**: All LLM outputs validated via Outlines + Pydantic.
5. **Observable**: structlog JSON logging, OpenTelemetry tracing.

## What NOT to Do
- Do NOT add cloud dependencies without explicit user opt-in
- Do NOT use Llama 4 models (explicitly excluded by project owner)
- Do NOT use sqlite-vss (deprecated; use sqlite-vec)
- Do NOT use mypy (use Pyright instead)
- Do NOT use synchronous SQLAlchemy (async only)
- Do NOT hardcode model names (use config)
- Do NOT skip type hints on public APIs
- Do NOT use print() — use structlog or Rich console

## Database
- 13 tables planned (Sprint 2): projects, findings, analysis_runs, file_index,
  embeddings, search_cache, agent_memory, config, etc.
- All models use SQLAlchemy 2.0 mapped_column style
- Alembic with render_as_batch=True for SQLite ALTER TABLE support
- WAL mode enabled by default for concurrent reads

## Testing Strategy
- Unit tests: pytest + pytest-asyncio
- Property tests: Hypothesis
- LLM evals: DeepEval + RAGAS
- Benchmarks: pytest-benchmark
- Coverage target: 80% for core modules
