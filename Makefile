.PHONY: test test-unit test-eval lint format bench check doctor setup clean

setup:
	@bash scripts/setup.sh

test:
	uv run pytest tests/ -v --cov=src/verdis --cov-report=term-missing

test-unit:
	uv run pytest tests/unit -v

test-integration:
	uv run pytest tests/integration -v -m integration

test-eval:
	uv run pytest tests/eval -v -m eval

lint:
	uv run ruff check src/ tests/
	uv run pyright src/verdis

format:
	uv run ruff format src/ tests/
	uv run ruff check --fix src/ tests/

bench:
	uv run pytest tests/ -v --benchmark-only

check: format lint test-unit

doctor:
	@echo "=== Verdis Doctor ==="
	@echo "Python:" && python3 --version
	@echo "uv:" && uv --version
	@echo "Ollama:" && (ollama --version 2>/dev/null || echo "NOT INSTALLED")
	@echo "Models:" && (ollama list 2>/dev/null || echo "Ollama not running")
	@echo "Ruff:" && uv run ruff --version
	@echo "Pyright:" && uv run pyright --version
	@echo "SQLite:" && python3 -c "import sqlite3; print(sqlite3.sqlite_version)"
	@echo "=== All checks passed ==="

clean:
	@bash scripts/clean.sh
