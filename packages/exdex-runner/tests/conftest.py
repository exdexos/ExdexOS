"""Shared pytest fixtures for exdex-runner."""

from __future__ import annotations

import pytest

from exdex_runner.i18n import set_language


@pytest.fixture(autouse=True)
def _default_english_locale():
    """Keep tests locale-independent regardless of the host system's LANG."""
    set_language("en")
    yield
    set_language("en")
