"""Sample file with intentional code issues for Verdis testing.

This file contains patterns that a code reviewer should flag.
"""

import subprocess


# Missing type hints
def process_data(data):
    result = []
    for item in data:
        result.append(item * 2)
    return result


# Bare except
def risky_operation():
    try:
        value = 1 / 0
    except:
        pass


# SQL injection risk
def get_user(user_id):
    import sqlite3

    conn = sqlite3.connect("db.sqlite")
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
    return cursor.fetchone()


# Hardcoded secret
API_KEY = "sk-1234567890abcdef"
DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"


# Magic numbers
def calculate_shipping(weight):
    if weight < 5:
        return weight * 2.99
    if weight < 20:
        return weight * 1.49 + 7.50
    return 42.00


# Missing docstring, complex function
def x(a, b, c, d, e):
    if a > 0:
        if b > 0:
            if c > 0:
                return a + b + c
            return a + b - c
        if d > 0:
            return a - b + d
        return a - b - d + e
    return 0


# Subprocess with shell=True
def run_command(cmd):
    return subprocess.call(cmd, shell=True)
