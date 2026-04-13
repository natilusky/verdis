# Demo Project

A small Python project with intentional code quality issues for demonstrating Verdis analysis.

## Expected Findings

Running `verdis review .` on this project should detect:

- **Security**: Hardcoded secret in `app.py`
- **Performance**: Inefficient list operations in `utils.py`
- **Code Quality**: Missing error handling, broad exception catches
- **Style**: Inconsistent naming conventions
