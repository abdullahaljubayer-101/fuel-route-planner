"""A Django cache backend on Vercel's Runtime Cache, used only when the app runs on Vercel.

Vercel functions do not share a disk, so the file cache used elsewhere would give every server
copy its own cache. The Runtime Cache is shared by all copies in a region (the app runs in one
region). Values are stored as JSON, which suits everything this app caches: geocoder answers,
routes and simplified route lines.

Each server copy also keeps a small in-memory copy of what it read or wrote. The Runtime Cache
is eventually consistent: in the live check, a read a second after a write sometimes missed,
and the trip fetched its route again. Reading the local copy first stops that on the same
server copy, and saves a network round trip on every warm request.
"""

from typing import Any

from django.core.cache.backends.base import DEFAULT_TIMEOUT, BaseCache
from django.core.cache.backends.locmem import LocMemCache
from vercel.cache import RuntimeCache, get_cache

# Every entry carries this tag, so clear() can expire them all at once.
TAG = "fuel-route-planner"
# The in-memory copy holds the most recent entries only (a coast-to-coast route is ~160 KB).
LOCAL_MAX_ENTRIES = 100


class VercelRuntimeCache(BaseCache):
    def __init__(self, location: str, params: dict[str, Any]) -> None:
        super().__init__(params)
        self._cache: RuntimeCache = get_cache(namespace=location or "fuel-route-planner")
        self._local = LocMemCache(
            f"{location}-local",
            {"TIMEOUT": params.get("TIMEOUT"), "OPTIONS": {"MAX_ENTRIES": LOCAL_MAX_ENTRIES}},
        )

    def get(self, key: str, default: Any = None, version: int | None = None) -> Any:  # noqa: ANN401
        full_key = self.make_and_validate_key(key, version=version)
        value = self._local.get(full_key)
        if value is None:
            value = self._cache.get(full_key)
            if value is not None:
                self._local.set(full_key, value)
        return default if value is None else value

    def set(
        self,
        key: str,
        value: Any,  # noqa: ANN401
        timeout: float | None = DEFAULT_TIMEOUT,
        version: int | None = None,
    ) -> None:
        if timeout is DEFAULT_TIMEOUT:
            timeout = self.default_timeout
        if timeout is not None and timeout <= 0:
            return  # Django's meaning: do not store
        options: dict[str, Any] = {"tags": [TAG]}
        if timeout is not None:
            options["ttl"] = int(timeout)
        full_key = self.make_and_validate_key(key, version=version)
        self._local.set(full_key, value, timeout)
        self._cache.set(full_key, value, options)

    def add(
        self,
        key: str,
        value: Any,  # noqa: ANN401
        timeout: float | None = DEFAULT_TIMEOUT,
        version: int | None = None,
    ) -> bool:
        if self.has_key(key, version=version):
            return False
        self.set(key, value, timeout, version)
        return True

    def has_key(self, key: str, version: int | None = None) -> bool:
        return self.get(key, version=version) is not None

    def delete(self, key: str, version: int | None = None) -> bool:
        full_key = self.make_and_validate_key(key, version=version)
        self._local.delete(full_key)
        self._cache.delete(full_key)
        return True

    def clear(self) -> None:
        self._local.clear()
        self._cache.expire_tag(TAG)
