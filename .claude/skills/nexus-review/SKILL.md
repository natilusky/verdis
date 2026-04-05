---
description: Run and analyze NEXUS code review on a target path
---

# nexus-review Skill

## When to Use
When working on the `nexus review` command or testing analysis output.

## Steps
1. Ensure Ollama is running: `ollama serve` (background)
2. Run analysis: `uv run nexus review <path>`
3. Check output format matches expected schema
4. Validate findings against actual code (no hallucinated line numbers)
5. Run eval tests: `uv run pytest tests/eval -v`

## Key Files
- `src/nexus/cli/main.py` — CLI entry point
- `src/nexus/engine/` — AnalysisEngine
- `src/nexus/validation/` — Output validation
- `tests/eval/` — LLM quality tests
