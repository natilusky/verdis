# Full Quality Check

Run the complete quality gate:

1. `uv run ruff format src/ tests/` — auto-format
2. `uv run ruff check src/ tests/ --fix` — lint + auto-fix
3. `uv run pyright src/nexus` — type check
4. `uv run pytest tests/unit -v` — unit tests
5. Report any failures with file, line, and error message

If all pass, respond with "All quality checks passed."
