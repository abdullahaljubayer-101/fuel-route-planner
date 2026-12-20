"""The Runtime Cache backend, run against the vercel-cache package's in-memory stand-in (what
the package uses when it is not on Vercel)."""

import uuid

import pytest
from django.core.cache.backends.base import DEFAULT_TIMEOUT

from config.vercel_cache import TAG, VercelRuntimeCache


class FakeRuntimeCache:
    def __init__(self) -> None:
        self.data: dict[str, object] = {}
        self.options: dict[str, object] = {}
        self.expired: list[str] = []

    def get(self, key: str) -> object:
        return self.data.get(key)

    def set(self, key: str, value: object, options: dict[str, object]) -> None:
        self.data[key] = value
        self.options[key] = options

    def delete(self, key: str) -> None:
        self.data.pop(key, None)

    def expire_tag(self, tag: str) -> None:
        self.expired.append(tag)
        self.data.clear()


@pytest.fixture
def backend(monkeypatch: pytest.MonkeyPatch) -> tuple[VercelRuntimeCache, FakeRuntimeCache]:
    fake = FakeRuntimeCache()
    monkeypatch.setattr("config.vercel_cache.get_cache", lambda namespace: fake)
    # A new name per test: Django's in-memory caches with the same name share their contents.
    return VercelRuntimeCache(f"test-{uuid.uuid4()}", {"TIMEOUT": 60}), fake


def test_set_get_delete(backend: tuple[VercelRuntimeCache, FakeRuntimeCache]) -> None:
    cache, fake = backend
    assert cache.get("route", "missing") == "missing"
    cache.set("route", {"miles": 2810.7})
    assert cache.get("route") == {"miles": 2810.7}
    (key,) = fake.options
    assert fake.options[key] == {"tags": [TAG], "ttl": 60}
    cache.set("other", [1, 2], timeout=5)
    assert fake.options[next(k for k in fake.options if k != key)]["ttl"] == 5  # type: ignore[index]
    assert cache.delete("route")
    assert not cache.has_key("route")


def test_add_and_special_timeouts(backend: tuple[VercelRuntimeCache, FakeRuntimeCache]) -> None:
    cache, fake = backend
    assert cache.add("a", 1)
    assert not cache.add("a", 2)
    assert cache.get("a") == 1
    cache.set("never", 1, timeout=0)  # Django: 0 means do not store
    assert cache.get("never") is None
    cache.set("forever", 1, timeout=None)
    assert {"tags": [TAG]} in fake.options.values()
    assert DEFAULT_TIMEOUT is not None


def test_a_local_copy_covers_a_slow_shared_cache(
    backend: tuple[VercelRuntimeCache, FakeRuntimeCache],
) -> None:
    cache, fake = backend
    cache.set("route", {"miles": 1})
    fake.data.clear()  # the shared cache has not caught up yet
    assert cache.get("route") == {"miles": 1}

    # Written by another server copy: read once from the shared cache, then kept locally.
    fake.data[cache.make_and_validate_key("other")] = 2
    assert cache.get("other") == 2
    fake.data.clear()
    assert cache.get("other") == 2


def test_clear_expires_the_tag(backend: tuple[VercelRuntimeCache, FakeRuntimeCache]) -> None:
    cache, fake = backend
    cache.set("a", 1)
    cache.clear()
    assert fake.expired == [TAG]
    assert cache.get("a") is None


def test_real_package_falls_back_to_memory_off_vercel(capsys: pytest.CaptureFixture[str]) -> None:
    cache = VercelRuntimeCache(f"test-{uuid.uuid4()}", {})
    cache.set("k", {"v": 1})
    assert cache.get("k") == {"v": 1}
