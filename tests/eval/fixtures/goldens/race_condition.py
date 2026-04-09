"""Golden: Race conditions and TOCTOU vulnerabilities."""

import os
from pathlib import Path


def safe_write(path: str, content: str) -> None:
    # TOCTOU: check then act — race condition
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(content)


def process_upload(filepath: str) -> str:
    # TOCTOU: file could change between check and read
    if os.path.isfile(filepath) and os.path.getsize(filepath) < 1_000_000:
        with open(filepath) as f:
            return f.read()
    return ""


_counter = 0


def increment() -> int:
    # Unsynchronized shared mutable state
    global _counter
    _counter += 1
    return _counter


def atomic_rename(src: str, dst: str) -> None:
    # TOCTOU: destination could be created between check and rename
    if not Path(dst).exists():
        os.rename(src, dst)
