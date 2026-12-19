"""Shared pytest fixtures for pipeline_smith.schema tests."""

from __future__ import annotations

from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).parent


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return _TESTS_DIR / "fixtures"


