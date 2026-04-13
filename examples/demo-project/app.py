"""Demo application with intentional issues for Verdis analysis."""

import os
import sqlite3

# Security issue: hardcoded secret
API_KEY = "sk-1234567890abcdef"

def get_user(user_id):
    """Fetch user from database."""
    # Security issue: SQL injection vulnerability
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
    return cursor.fetchone()

def process_data(items):
    """Process a list of items."""
    # Code quality: broad exception catch
    try:
        results = []
        for item in items:
            results.append(item.strip().lower())
        return results
    except Exception:
        return []

def load_config():
    """Load configuration."""
    # Code quality: no error handling for missing file
    with open("config.json") as f:
        import json
        return json.load(f)
