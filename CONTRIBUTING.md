# Contributing to NEXUS

Thank you for your interest in contributing to NEXUS!

## Developer Setup

```bash
git clone https://github.com/YOUR_USERNAME/nexus.git
cd nexus
bash scripts/setup.sh
make check
```

## Contribution Types

- Bug fixes
- New analysis agents (follow the agent template in `prompts/`)
- Documentation improvements
- Performance optimizations
- Test coverage improvements

## Submission Process

1. Fork the repository
2. Create a feature branch: `git checkout -b feat/your-feature`
3. Make changes following the code style in CLAUDE.md
4. Run `make check` (must pass)
5. Commit with conventional commits: `feat(agents): add DBA agent`
6. Submit a pull request with a clear description

## Conventional Commits

We use conventional commits for automatic changelog generation:

- `feat:` — new feature
- `fix:` — bug fix
- `docs:` — documentation only
- `refactor:` — code change that neither fixes nor adds
- `test:` — adding or updating tests
- `chore:` — tooling, CI, dependencies

## Code Standards

- Python 3.12+ with type hints on all public functions
- Pyright strict mode must pass
- Ruff lint and format must pass
- Google-style docstrings
- 80%+ test coverage for new modules
- Async-first for I/O operations

## Reporting Issues

Use GitHub Issues with the bug report or feature request template.
Include: description, steps to reproduce, expected vs actual behavior,
and your environment (OS, RAM, Python version).
