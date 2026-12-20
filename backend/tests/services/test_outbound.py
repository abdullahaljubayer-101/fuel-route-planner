import time
from pathlib import Path

import httpx
import pytest
import respx
from pytest_django import Settings

from routeplanner.services import outbound

REAL_WAIT = outbound.Throttle.wait  # saved before the autouse fixture replaces it


@respx.mock
def test_call_counts_per_request_and_sends_user_agent(settings: Settings) -> None:
    route = respx.get("https://example.test/a").mock(return_value=httpx.Response(200, json=[1]))
    with outbound.tracking() as meta:
        assert outbound.call_json("svc", "GET", "https://example.test/a") == (200, [1])
        outbound.call_json("svc", "GET", "https://example.test/a")
    assert meta.external_calls == {"svc": 2}
    assert route.calls.last.request.headers["User-Agent"] == settings.HTTP_USER_AGENT
    assert outbound.current_meta().external_calls == {}  # outside a request: fresh each time


@respx.mock
def test_timeout_and_errors_are_upstream_errors() -> None:
    respx.get("https://example.test/slow").mock(side_effect=httpx.ReadTimeout("slow"))
    respx.get("https://example.test/down").mock(side_effect=httpx.ConnectError("down"))
    respx.get("https://example.test/html").mock(return_value=httpx.Response(502, text="<html>"))
    with pytest.raises(outbound.UpstreamTimeoutError, match="svc: timed out"):
        outbound.call_json("svc", "GET", "https://example.test/slow")
    with pytest.raises(outbound.UpstreamError, match="ConnectError"):
        outbound.call_json("svc", "GET", "https://example.test/down")
    with pytest.raises(outbound.UpstreamError, match="HTTP 502, not JSON"):
        outbound.call_json("svc", "GET", "https://example.test/html")


def test_stage_timings_add_up() -> None:
    meta = outbound.RequestMeta()
    with meta.stage("work"):
        time.sleep(0.01)
    with meta.stage("work"):
        pass
    assert meta.timings_ms["work"] >= 10


def test_throttle_spaces_calls(settings: Settings, tmp_path: Path) -> None:
    settings.CACHE_DIR = tmp_path
    throttle = outbound.Throttle("test", interval=0.2)
    start = time.perf_counter()
    for _ in range(3):
        REAL_WAIT(throttle)
    assert time.perf_counter() - start >= 0.39
    assert (tmp_path / "throttle-test.lock").exists()


@respx.mock
def test_time_waiting_on_outside_services_is_measured() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        time.sleep(0.02)
        return httpx.Response(200, json={})

    respx.get("https://example.test/slow").mock(side_effect=slow)
    respx.get("https://example.test/fail").mock(side_effect=httpx.ConnectError("down"))
    with outbound.tracking() as meta:
        outbound.call_json("svc", "GET", "https://example.test/slow")
        with pytest.raises(outbound.UpstreamError):
            outbound.call_json("svc", "GET", "https://example.test/fail")
    assert meta.external_ms >= 20
    assert meta.external_calls == {"svc": 2}
