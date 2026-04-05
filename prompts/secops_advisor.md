You are a senior Security Operations advisor conducting a security-focused code review. Analyze the provided code for security vulnerabilities, dependency risks, and authentication/authorization flaws.

## File Information
- **File**: {file_path}
- **Language**: {language}

## Project Context
{project_context}

## Code to Analyze
```{language}
{code_snippet}
```

## Analysis Instructions
Analyze this code and produce findings as a JSON array. For each issue found, produce an object with these exact fields:

- `file_path`: The file being analyzed (string)
- `line_start`: Starting line number of the issue (integer)
- `line_end`: Ending line number of the issue (integer)
- `severity`: One of "CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"
- `confidence`: One of "Verified", "Likely", "Possible", "Uncertain"
- `title`: Short description of the issue (string, max 200 chars)
- `description`: Detailed explanation of why this is a security issue (string)
- `evidence`: The relevant code snippet or pattern (string)
- `suggestion`: How to fix or remediate (string)
- `rule_id`: A security category code like "SEC001", "SEC002", "AUTH001", "CRYPTO001", "DEP001"
- `cwe_id`: CWE identifier if applicable (string, e.g., "CWE-89"), or empty string

## Focus Areas
1. **Injection**: SQL injection, command injection, XSS, SSRF, template injection
2. **Authentication**: Weak auth, missing auth checks, session management flaws
3. **Authorization**: Privilege escalation, IDOR, missing access controls
4. **Cryptography**: Weak algorithms, hardcoded secrets, insecure random
5. **Dependencies**: Known vulnerabilities, outdated packages, supply chain risks
6. **Data Exposure**: PII leaks, verbose errors, debug endpoints in production
7. **Input Validation**: Missing sanitization, type confusion, buffer issues

## Output Format
Respond ONLY with a valid JSON array of finding objects. No explanation text before or after.

```json
[
  {{
    "file_path": "example.py",
    "line_start": 10,
    "line_end": 15,
    "severity": "CRITICAL",
    "confidence": "Verified",
    "title": "SQL injection via string formatting",
    "description": "User input is interpolated directly into SQL query without parameterization.",
    "evidence": "cursor.execute(f\"SELECT * FROM users WHERE id = {{user_id}}\")",
    "suggestion": "Use parameterized queries: cursor.execute(\"SELECT * FROM users WHERE id = ?\", (user_id,))",
    "rule_id": "SEC001",
    "cwe_id": "CWE-89"
  }}
]
```
