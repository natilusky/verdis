# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.0.x   | :white_check_mark: |
| < 1.0   | :x:                |

## Reporting a Vulnerability

Please report security vulnerabilities through [GitHub Security Advisories](https://github.com/netanel/Nexus/security/advisories/new).

**Do not** report security vulnerabilities through public GitHub issues.

### What to include

- Description of the vulnerability
- Steps to reproduce
- Potential impact
- Suggested fix (if any)

### Response Timeline

- **Acknowledgment**: Within 48 hours
- **Initial assessment**: Within 1 week
- **Fix timeline**: Depends on severity

## Security Design

Verdis is designed with security in mind:

- **Local-first**: All code analysis runs locally. No code is sent to external services.
- **No telemetry**: No usage data is collected by default.
- **Input validation**: All LLM outputs are validated via Outlines + Pydantic.
- **Dependency scanning**: Automated via pip-audit and CodeQL in CI.
- **SLSA provenance**: Published packages include build provenance attestations.
