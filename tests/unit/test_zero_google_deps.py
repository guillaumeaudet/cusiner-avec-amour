"""Enforce the zero-Google / zero-OAuth / zero-network dependency policy."""

import re
from pathlib import Path

import pytest

FORBIDDEN_PATTERNS = [
    r"googleapiclient",
    r"google\.auth",
    r"google_auth_oauthlib",
    r"google-api-python-client",
    r"from\s+google",
    r"import\s+google",
    r"requests\.get",
    r"httpx\.get",
    r"urllib\.request\.urlopen",
    r"python-dotenv",
    r"dotenv",
    r"oauth",
    r"OAuth",
]

SRC_DIR = Path("src/docbuilder")


def test_zero_forbidden_imports() -> None:
    """No source file contains forbidden google/network/oauth/dotenv patterns."""
    failures: list[tuple[Path, str]] = []
    for path in SRC_DIR.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for pattern in FORBIDDEN_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                failures.append((path, pattern))

    assert not failures, f"Forbidden patterns found: {failures}"
