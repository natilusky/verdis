"""Sample code with multiple issue types mixed together."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def authenticate_user(username: str, password: str, db_conn) -> bool:
    """Authenticate user with security and performance issues.

    SECURITY: SQL injection via string interpolation.
    ERROR HANDLING: Bare except clause.
    PERFORMANCE: N+1 query for checking permissions.
    """
    try:
        # Bad: SQL injection vulnerability
        cursor = db_conn.cursor()
        query = f"SELECT * FROM users WHERE username = '{username}'"
        cursor.execute(query)
        user = cursor.fetchone()

        if not user:
            return False

        # Bad: N+1 - query for each permission instead of JOIN
        permissions = []
        for _ in range(len(user["groups"])):
            cursor.execute("SELECT * FROM permissions WHERE user_id = ?", (user["id"],))
            permissions.append(cursor.fetchone())

        # Bad: Bare except
    except:
        return False

    return True


def process_batch_data(file_paths: list[str]) -> dict:
    """Process batch of files with multiple issues.

    ERROR HANDLING: Silent failures, no logging.
    PERFORMANCE: Synchronous I/O in loop.
    """
    results = {"success": [], "failed": []}

    for file_path in file_paths:
        try:
            with open(file_path) as f:
                content = f.read()
            # Simulate blocking processing
            processed = content.encode().decode().upper()
            results["success"].append(processed)
        except:
            # Bad: Silent failure, no error details
            results["failed"].append(file_path)

    return results


def generate_report(data: list[dict], filter_term: str) -> dict:
    """Generate report with multiple issues.

    PERFORMANCE: O(n^2) lookups, inefficient filtering.
    ERROR HANDLING: Inadequate exception handling.
    """
    # Bad: O(n) membership check in loop - should use set
    excluded_ids = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89]

    try:
        filtered = []
        for item in data:
            if item["id"] not in excluded_ids:  # noqa: SIM102  # O(n) lookup
                if filter_term.lower() in item["name"].lower():
                    filtered.append(item)

        # Bad: Exception handling too broad
        report = {
            "total": len(data),
            "filtered": len(filtered),
            "items": filtered,
        }
        return report  # noqa: RET504
    except:
        return {"error": "Unknown error occurred"}


def unsafe_config_parser(config_str: str) -> dict:
    """Parse configuration with security and error handling issues.

    SECURITY: eval() is used - allows arbitrary code execution.
    ERROR HANDLING: Poor exception messages.
    """
    try:
        # CRITICAL: Never use eval() on untrusted input!
        config = eval(config_str)  # noqa: S307
        return config  # noqa: RET504
    except Exception:
        # Bad: No error details
        logger.error("Config parse failed")
        return {}


def api_request_handler(endpoint: str, params: dict) -> dict:
    """Handle API requests with multiple issues.

    SECURITY: No input validation.
    ERROR HANDLING: Swallowed exceptions.
    PERFORMANCE: Could use connection pooling.
    """
    import requests

    try:
        # Bad: No timeout, no validation
        url = f"https://api.example.com/{endpoint}"
        response = requests.get(url, params=params)  # noqa: S113
        response.raise_for_status()
        return response.json()
    except:
        # Bad: Lost error context
        print("API request failed")
        return {}
