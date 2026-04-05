#!/usr/bin/env bash
set -euo pipefail

echo "=== NEXUS Development Setup ==="

# Check Python
echo "Checking Python..."
python3 --version || { echo "ERROR: Python 3.12+ required"; exit 1; }

# Check uv
echo "Checking uv..."
if ! command -v uv &> /dev/null; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi
uv --version

# Install dependencies
echo "Installing dependencies..."
uv sync --all-extras

# Install pre-commit hooks
echo "Setting up pre-commit..."
uv run pre-commit install

# Check Ollama
echo "Checking Ollama..."
if command -v ollama &> /dev/null; then
    echo "Ollama: $(ollama --version)"
    echo "Pulling Gemma 4 (this may take a while)..."
    ollama pull gemma4:26b || echo "WARNING: Could not pull Gemma 4. Pull manually later."
else
    echo "WARNING: Ollama not installed. Install from https://ollama.ai"
fi

# Verify import
echo "Verifying NEXUS package..."
uv run python -c "import nexus; print(f'NEXUS v{nexus.__version__} ready')"

echo ""
echo "=== Setup Complete ==="
echo "Run 'make check' to verify everything works."
