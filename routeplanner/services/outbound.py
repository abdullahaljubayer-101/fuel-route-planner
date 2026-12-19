"""Every call to an outside service goes through here: one shared client with timeouts, a
per-request count of calls, per-stage timings and an optional rate limit."""

import contextlib
import threading
import time
from collections import Counter
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import httpx
from django.conf import settings

try:  # Unix: one lock shared by every worker process on the machine.
    import fcntl
except ImportError:  # pragma: no cover - Windows falls back to a per-process lock
    fcntl = None  # type: ignore[assignment]


class UpstreamError(Exception):
    """An outside service failed or answered with something we cannot use (HTTP 502)."""

    def __init__(self, service: str, detail: str) -> None:
        self.service = service
        super().__init__(f"{service}: {detail}")


class UpstreamTimeoutError(UpstreamError):
    """An outside service did not answer in time (HTTP 504)."""


@dataclass
class RequestMeta:
    """What one API request cost: outside calls per service, cache use and stage timings.

    `external_ms` is the time spent waiting on outside services (including the rate limit), so
    the time spent on our side is the total minus that.
    """

    external_calls: Counter[str] = field(default_factory=Counter)
    cache: dict[str, str] = field(default_factory=dict)
    timings_ms: dict[str, float] = field(default_factory=dict)
    external_ms: float = 0.0

    @contextlib.contextmanager
    def stage(self, name: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed = (time.perf_counter() - start) * 1000
            self.timings_ms[name] = round(self.timings_ms.get(name, 0.0) + elapsed, 2)


_current: ContextVar[RequestMeta | None] = ContextVar("request_meta", default=None)


@contextlib.contextmanager
def tracking() -> Iterator[RequestMeta]:
    meta = RequestMeta()
    token = _current.set(meta)
    try:
        yield meta
    finally:
        _current.reset(token)


def current_meta() -> RequestMeta:
    """The meta of the request being handled, or a throwaway one outside a request."""
    return _current.get() or RequestMeta()


class Throttle:
    """At most one call per `interval` seconds for the whole machine (all processes)."""

    def __init__(self, name: str, interval: float) -> None:
        self.name = name
        self.interval = interval
        self._thread_lock = threading.Lock()

    def _path(self) -> Path:
        directory = Path(settings.CACHE_DIR)
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"throttle-{self.name}.lock"

    def wait(self) -> None:
        with self._thread_lock, self._path().open("a+") as fh:
            if fcntl is not None:
                fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                fh.seek(0)
                text = fh.read().strip()
                last = float(text) if text else 0.0
                delay = last + self.interval - time.time()
                if delay > 0:
                    time.sleep(delay)
                fh.seek(0)
                fh.truncate()
                fh.write(repr(time.time()))
                fh.flush()
            finally:
                if fcntl is not None:
                    fcntl.flock(fh, fcntl.LOCK_UN)


@cache
def client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": settings.HTTP_USER_AGENT, "Accept": "application/json"},
        timeout=httpx.Timeout(
            settings.HTTP_READ_TIMEOUT_S, connect=settings.HTTP_CONNECT_TIMEOUT_S
        ),
        follow_redirects=False,
    )


def call_json(
    service: str,
    method: str,
    url: str,
    *,
    params: dict[str, str | int] | None = None,
    body: dict[str, Any] | None = None,
    throttle: Throttle | None = None,
) -> tuple[int, Any]:
    """Make one counted call and return (status code, parsed JSON). Raises UpstreamError."""
    meta = current_meta()
    started = time.perf_counter()
    try:
        if throttle is not None:
            throttle.wait()
        meta.external_calls[service] += 1
        response = client().request(method, url, params=params, json=body)
    except httpx.TimeoutException as exc:
        raise UpstreamTimeoutError(service, "timed out") from exc
    except httpx.HTTPError as exc:
        raise UpstreamError(service, f"request failed ({type(exc).__name__})") from exc
    finally:
        meta.external_ms += (time.perf_counter() - started) * 1000
    try:
        return response.status_code, response.json()
    except ValueError as exc:
        raise UpstreamError(service, f"HTTP {response.status_code}, not JSON") from exc
