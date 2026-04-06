"""Sample code with poor error handling for testing."""

from __future__ import annotations


def process_file(file_path: str) -> str:
    """Process a file and return contents.

    VULNERABILITY: Bare except clause swallows all exceptions.
    """
    try:
        with open(file_path) as f:
            content = f.read()
            return content.upper()
    except:
        # Bad: This swallows KeyboardInterrupt, SystemExit, etc.
        return ""


def fetch_data_from_api(url: str) -> dict:
    """Fetch JSON data from API.

    VULNERABILITY: Exception is caught but not logged or re-raised.
    """
    import requests

    try:
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception:
        # Silent failure - caller has no idea what went wrong
        return {}


def parse_json_safely(json_str: str) -> dict:
    """Parse JSON string safely.

    VULNERABILITY: Bare except loses exception context.
    """
    import json

    try:
        return json.loads(json_str)
    except:
        # Bad: Nobody knows what went wrong
        print("Error parsing JSON")
        return {}


def database_operation(sql: str, db_conn) -> list:
    """Execute database query.

    VULNERABILITY: Multiple issues - bare except and swallowed errors.
    """
    try:
        cursor = db_conn.cursor()
        cursor.execute(sql)
        return cursor.fetchall()
    except:
        # Lost error details
        pass
