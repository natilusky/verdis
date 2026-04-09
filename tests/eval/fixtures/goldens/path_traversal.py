"""Golden: Path traversal vulnerabilities."""

from pathlib import Path


def read_user_file(filename: str) -> str:
    # No sanitization — path traversal possible
    with open(f"/app/uploads/{filename}") as f:
        return f.read()


def serve_static(asset: str) -> bytes:
    # User controls path component
    base = Path("/var/www/static")
    target = base / asset  # No check that result is under base
    return target.read_bytes()


def save_avatar(username: str, data: bytes) -> None:
    # Username could contain ../
    path = Path(f"/app/avatars/{username}.png")
    path.write_bytes(data)
