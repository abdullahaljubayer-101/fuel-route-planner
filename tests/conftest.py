"""Shared test setup: every test gets an empty in-memory cache and its own lock folder, and
no test can reach the network (respx blocks unmocked calls where it is active)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from django.core.cache import cache
from pytest_django import Settings

from routeplanner.services import outbound


@pytest.fixture(autouse=True)
def isolated_cache(settings: Settings, tmp_path: Path) -> Iterator[None]:
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    settings.CACHE_DIR = tmp_path / "cache"
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rate limits are tested on their own; elsewhere they would only slow the tests down."""
    monkeypatch.setattr(outbound.Throttle, "wait", lambda self: None)
