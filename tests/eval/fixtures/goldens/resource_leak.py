"""Golden: Resource leaks — unclosed files, connections, etc."""

import sqlite3


def read_config(path: str) -> str:
    # File handle never closed
    f = open(path)
    content = f.read()
    return content


def query_db(query: str) -> list:
    # Connection never closed
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    cursor.execute(query)
    return cursor.fetchall()


def copy_file(src: str, dst: str) -> None:
    # Source file handle never closed on error
    source = open(src, "rb")
    dest = open(dst, "wb")
    dest.write(source.read())
    dest.close()
    source.close()


def read_multiple(paths: list[str]) -> list[str]:
    results = []
    for p in paths:
        # If one file fails, previous handles leak
        f = open(p)
        results.append(f.read())
        f.close()
    return results
