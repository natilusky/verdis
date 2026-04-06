---
description: Run and analyze Verdis code review on a target path
---

# verdis-review Skill

## When to Use
When working on the `verdis review` command or testing analysis output.

## Steps
1. Ensure Ollama is running: `ollama serve` (background)
2. Run analysis: `uv run verdis review <path>`
3. Check output format matches expected schema
4. Validate findings against actual code (no hallucinated line numbers)
5. Run eval tests: `uv run pytest tests/eval -v`

## Key Files
- `src/verdis/cli/main.py` — CLI entry point
- `src/verdis/engine/` — AnalysisEngine
- `src/verdis/validation/` — Output validation
- `tests/eval/` — LLM quality tests
