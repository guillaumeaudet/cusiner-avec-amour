"""Pytest fixtures and helpers for the test suite."""

import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True, scope="session")
def ensure_fixtures() -> None:
    """Generate fixtures if they are missing."""
    standard = Path(__file__).parent / "fixtures" / "standard_recipe.docx"
    if standard.exists() and standard.stat().st_size > 0:
        return
    result = subprocess.run(
        [sys.executable, "tests/fixtures/build_fixtures.py"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip(f"Could not generate fixtures: {result.stderr}")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-snapshots",
        action="store_true",
        default=False,
        help="Regenerate snapshot files for parser tests",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "snapshot: tests that compare golden snapshots")
