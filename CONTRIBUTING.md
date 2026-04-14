# Contributing to Verdis

Thank you for your interest in contributing to Verdis!

## Development Setup

```bash
# Clone the repository
git clone https://github.com/netanel/Nexus.git
cd Nexus

# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install all dependencies
uv sync --all-extras

# Verify setup
uv run verdis doctor
```

## Code Style

- **Formatter**: Ruff (`uv run ruff format src/ tests/`)
- **Linter**: Ruff (`uv run ruff check src/ tests/`)
- **Type checker**: Pyright strict mode (`uv run pyright src/verdis`)
- **Line length**: 100 characters
- **Docstrings**: Google style
- **Type hints**: Required on all public functions

## Testing

```bash
# Run all tests
uv run pytest

# Unit tests only
uv run pytest tests/unit

# With coverage
uv run pytest tests/unit --cov=src/verdis --cov-branch

# Property tests
uv run pytest tests/property
```

## Pull Request Process

1. Fork the repository and create a feature branch
2. Make your changes with tests
3. Ensure `uv run ruff format src/ tests/` and `uv run ruff check src/ tests/` pass
4. Ensure `uv run pyright src/verdis` passes
5. Ensure `uv run pytest tests/unit` passes
6. Submit a pull request with a clear description

## Architecture

See the [README](README.md) for architecture overview and module map.

## License

By contributing, you agree that your contributions will be licensed under the Apache License 2.0.
