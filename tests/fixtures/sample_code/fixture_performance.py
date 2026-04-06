"""Sample code with performance issues for testing."""

from __future__ import annotations


def n_plus_one_query(user_ids: list[int], db_conn) -> list[dict]:
    """Load users and their posts (N+1 query problem).

    PERFORMANCE: One query per user = 1 + N queries total.
    """
    users = []
    for user_id in user_ids:
        cursor = db_conn.cursor()
        # Query 1: Get user
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()

        # Query 2+: Get posts for each user (N additional queries)
        cursor.execute("SELECT * FROM posts WHERE user_id = ?", (user_id,))
        user["posts"] = cursor.fetchall()
        users.append(user)

    return users


def blocking_io_in_loop(file_list: list[str]) -> list[str]:
    """Process files synchronously in a loop.

    PERFORMANCE: Blocking I/O prevents parallel processing.
    """
    results = []
    for file_path in file_list:
        # Blocking read - waits for each file before next
        with open(file_path) as f:
            content = f.read()
        # Simulate processing
        processed = content.upper()
        results.append(processed)
    return results


def inefficient_list_operations(data: list[dict]) -> list[dict]:
    """Filter and transform list inefficiently.

    PERFORMANCE: Creates intermediate lists; O(n) lookups in list.
    """
    # Bad: Check membership in list O(n) instead of set O(1)
    blacklist = ["admin", "root", "system"]
    filtered = []
    for item in data:
        if item["name"] not in blacklist:
            filtered.append(item)

    # Another pass: O(n^2) nested loop
    result = []
    for item in filtered:
        duplicates = 0
        for other in filtered:
            if item["id"] == other["id"]:
                duplicates += 1
        if duplicates == 1:
            result.append(item)

    return result


def deeply_nested_loops(matrix: list[list[int]]) -> int:
    """Sum matrix with inefficient nesting.

    PERFORMANCE: O(n^3) algorithm for O(n^2) problem.
    """
    total = 0
    # Triple nested loop for O(n^3) - highly inefficient
    for row in matrix:
        for value in row:
            for _ in range(len(matrix)):
                total += value
    return total
