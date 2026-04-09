"""Golden test fixture: Insecure deserialization.

WARNING: This file contains INTENTIONALLY VULNERABLE code for testing
that Verdis correctly identifies deserialization risks. Do NOT use
this code in production. These are evaluation goldens.
"""

import pickle  # noqa: S403
import shelve

import yaml


def load_user_session(data: bytes) -> dict:
    # INTENTIONALLY VULNERABLE — pickle.loads on untrusted input
    return pickle.loads(data)  # noqa: S301


def restore_cache(path: str) -> dict:
    # INTENTIONALLY VULNERABLE — shelve uses pickle under the hood
    with shelve.open(path) as db:
        return dict(db)


def parse_yaml_config(content: str) -> dict:
    # INTENTIONALLY VULNERABLE — yaml.load without SafeLoader
    return yaml.load(content)  # noqa: S506
