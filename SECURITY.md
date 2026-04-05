# Security Policy

## Reporting Vulnerabilities

Do NOT file public GitHub issues for security vulnerabilities.

Please report security issues by opening a private security advisory
on GitHub or by contacting the maintainer directly.

Include:
- Description of the vulnerability
- Affected versions
- Steps to reproduce
- Proof of concept (if possible)

Expected response time: within 48 hours.

## Security Practices

- All dependencies scanned via `uv audit`
- Ruff "S" (bandit) security rules enabled
- No credentials stored in code or config
- SQLite injection prevented via parameterized queries
- LLM outputs validated via Outlines + Pydantic (no raw execution)
- MCP sandbox restricts agent filesystem access
- NeMo Guardrails for runtime AI safety (Sprint 7)

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.x.x   | Yes (pre-release) |
