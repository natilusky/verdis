---
description: Run Verdis test suite and debug failures
---

# verdis-test Skill

## When to Use
After code changes, before commits, or when investigating test failures.

## Steps
1. Run full suite: `make check` (format + lint + test)
2. Run unit only: `uv run pytest tests/unit -v`
3. Run with coverage: `uv run pytest --cov=src/verdis --cov-report=term-missing`
4. Run specific test: `uv run pytest tests/unit/test_<module>.py -v -k <test_name>`
5. Run benchmarks: `make bench`

## Debugging
- Check test fixtures in `tests/fixtures/`
- For async test issues, verify `asyncio_mode = "auto"` in pyproject.toml
- For Ollama-dependent tests, mark with `@pytest.mark.integration`

## Key Files
- `pyproject.toml` — pytest config section
- `tests/conftest.py` — shared fixtures
- `tests/unit/` — unit tests (no Ollama needed)
- `tests/integration/` — requires running Ollama
- `tests/eval/` — LLM quality evaluation tests
