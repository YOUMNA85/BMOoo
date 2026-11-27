"""Tiny .env loader (no external dependency).

Usage:
    from bmo.envfile import load_dotenv_file
    load_dotenv_file(".env")
"""

import os


def load_dotenv_file(path: str) -> None:
    """Load KEY=VALUE lines from a .env file into os.environ.

    Existing environment variables are NOT overwritten.
    Lines starting with # and blank lines are ignored.
    """
    if not path or not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            # strip surrounding quotes if present
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if key and value and key not in os.environ:
                os.environ[key] = value
