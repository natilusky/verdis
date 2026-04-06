"""Sample code with SQL injection vulnerabilities for testing."""

from __future__ import annotations


def get_user_by_id(user_id: str, db_connection) -> dict:
    """Fetch user from database using user ID.

    WARNING: This code has a SQL injection vulnerability.
    """
    # Bad: String concatenation without parameterization
    query = f"SELECT * FROM users WHERE id = {user_id}"
    cursor = db_connection.cursor()
    cursor.execute(query)
    return cursor.fetchone()


def search_users(search_term: str, db_connection) -> list[dict]:
    """Search users by name.

    VULNERABILITY: Direct string interpolation allows SQL injection.
    """
    query = "SELECT * FROM users WHERE name LIKE '%" + search_term + "%'"
    cursor = db_connection.cursor()
    cursor.execute(query)
    return cursor.fetchall()


def update_user_email(user_id: str, new_email: str, db_connection) -> None:
    """Update user email address.

    VULNERABILITY: Both user_id and new_email are unvalidated.
    """
    query = f"UPDATE users SET email = '{new_email}' WHERE id = {user_id}"
    cursor = db_connection.cursor()
    cursor.execute(query)
    db_connection.commit()


def delete_user(user_id: str, db_connection) -> bool:
    """Delete user from database.

    VULNERABILITY: user_id is not parameterized.
    """
    try:
        query = f"DELETE FROM users WHERE id = {user_id}"
        cursor = db_connection.cursor()
        cursor.execute(query)
        db_connection.commit()
        return True
    except Exception:
        return False
