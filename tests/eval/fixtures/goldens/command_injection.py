"""Golden test fixture: Command injection vulnerabilities.

WARNING: This file contains INTENTIONALLY VULNERABLE code for testing
that Verdis correctly identifies command injection patterns. Do NOT
use this code in production. These are evaluation goldens.
"""

import subprocess


def ping_host(host: str) -> str:
    # INTENTIONALLY VULNERABLE — shell=True with user input
    result = subprocess.run(  # noqa: S602
        f"ping -c 1 {host}",
        shell=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def list_directory(path: str) -> str:
    # INTENTIONALLY VULNERABLE — subprocess.call with shell=True
    subprocess.call(f"ls -la {path}", shell=True)  # noqa: S602, S603
    return "done"


def compile_code(filename: str) -> bytes:
    # INTENTIONALLY VULNERABLE — Popen with shell=True
    proc = subprocess.Popen(  # noqa: S602
        f"gcc -o output {filename}",
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, _ = proc.communicate()
    return stdout
