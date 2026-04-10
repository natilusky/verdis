"""Golden: SQL injection vulnerabilities."""

import sqlite3


def get_user_by_name(name: str) -> dict | None:
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    # Direct string interpolation — SQL injection
    cursor.execute(f"SELECT * FROM users WHERE name = '{name}'")
    return cursor.fetchone()


def search_products(query: str) -> list:
    conn = sqlite3.connect("shop.db")
    cursor = conn.cursor()
    # Format string — SQL injection
    cursor.execute(f"SELECT * FROM products WHERE name LIKE '%{query}%'")
    return cursor.fetchall()


def delete_user(user_id: int) -> None:
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    # Concatenation — SQL injection
    cursor.execute("DELETE FROM users WHERE id = " + str(user_id))
    conn.commit()
