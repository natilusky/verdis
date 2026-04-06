"""Sample clean code with no issues (negative test case)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def fetch_user_data(user_id: int, db_connection: Any) -> dict | None:
    """Fetch user data from database using parameterized query.

    Args:
        user_id: The user ID to fetch.
        db_connection: Database connection object.

    Returns:
        User data dictionary or None if not found.

    Raises:
        ValueError: If user_id is invalid.
        DatabaseError: If database query fails.
    """
    if user_id <= 0:
        raise ValueError(f"Invalid user_id: {user_id}")

    try:
        cursor = db_connection.cursor()
        # Good: Using parameterized query
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        result = cursor.fetchone()
        return result  # noqa: RET504
    except Exception as e:
        logger.error("Failed to fetch user", user_id=user_id, exc_info=True)
        raise


def process_file_safely(file_path: str) -> str:
    """Process file with proper error handling.

    Args:
        file_path: Path to file to process.

    Returns:
        Processed file content.

    Raises:
        FileNotFoundError: If file does not exist.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    try:
        content = path.read_text(encoding="utf-8")
        return content.upper()
    except OSError as e:
        logger.error("Failed to read file", path=file_path, exc_info=True)
        raise


async def fetch_data_concurrently(urls: list[str]) -> list[dict]:
    """Fetch data from multiple URLs concurrently.

    Args:
        urls: List of URLs to fetch.

    Returns:
        List of fetched data dictionaries.
    """
    import aiohttp

    results = []
    try:
        async with aiohttp.ClientSession() as session:
            tasks = [fetch_single_url(session, url) for url in urls]
            import asyncio

            results = await asyncio.gather(*tasks, return_exceptions=False)
    except Exception as e:
        logger.error("Concurrent fetch failed", exc_info=True)
        raise

    return results


async def fetch_single_url(session: Any, url: str) -> dict:
    """Fetch single URL with timeout.

    Args:
        session: aiohttp session.
        url: URL to fetch.

    Returns:
        Response data as dictionary.
    """
    try:
        async with session.get(url, timeout=10) as response:
            response.raise_for_status()
            return await response.json()
    except Exception as e:
        logger.warning("Failed to fetch URL", url=url, error=str(e))
        return {}


def calculate_statistics(values: list[float]) -> dict[str, float]:
    """Calculate statistics for a list of values.

    Args:
        values: List of numeric values.

    Returns:
        Dictionary with min, max, mean, and median.
    """
    if not values:
        raise ValueError("Values list cannot be empty")

    import statistics

    sorted_values = sorted(values)
    return {
        "min": min(values),
        "max": max(values),
        "mean": statistics.mean(values),
        "median": statistics.median(sorted_values),
    }
