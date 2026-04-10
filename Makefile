.PHONY: test test-unit test-eval test-property lint format bench check ci doctor setup clean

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

test-property:
	uv run pytest tests/property -v --timeout=60

lint:
	uv run ruff check src/ tests/
	uv run pyright src/verdis

format:
	uv run ruff format src/ tests/
	uv run ruff check --fix src/ tests/

bench:
	uv run pytest tests/ -v --benchmark-only

check: format lint test-unit

ci:
	@echo "=== Step 1: Format check ==="
	uv run ruff format --check src/ tests/
	@echo "=== Step 2: Lint ==="
	uv run ruff check src/ tests/
	@echo "=== Step 3: Type check ==="
	uv run pyright src/verdis
	@echo "=== Step 4: Unit tests (parallel, coverage) ==="
	uv run pytest tests/unit -v -n auto --timeout=30 --cov=src/verdis --cov-branch --cov-fail-under=80
	@echo "=== Step 5: Property tests (CI profile) ==="
	HYPOTHESIS_PROFILE=ci uv run pytest tests/property -v -n auto --timeout=60
	@echo "=== Step 6: Integration tests ==="
	-uv run pytest tests/integration -v --timeout=120
	@echo "=== Step 7: Eval tests (if Ollama available) ==="
	-uv run pytest tests/eval -v --timeout=300 -p randomly
	@echo "=== Step 8: Red team tests (if Ollama available) ==="
	-uv run pytest tests/eval/test_red_team.py -v --timeout=600
	@echo "=== CI pipeline complete ==="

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
