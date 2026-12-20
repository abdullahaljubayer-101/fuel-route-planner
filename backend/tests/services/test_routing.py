import gzip
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from pytest_django import Settings

from routeplanner.services import outbound
from routeplanner.services.routing import NoRouteError, choose_provider, get_route

FIXTURES = Path(__file__).parent.parent / "fixtures"
LA, PHOENIX, NEW_YORK = (34.0522, -118.2437), (33.4484, -112.0740), (40.7128, -74.0060)
VALHALLA = "https://valhalla1.openstreetmap.de/route"
OSRM = "https://router.project-osrm.org/route/v1/driving/"


def fixture(name: str) -> Any:
    """Real answers saved from the live check on 17 Dec 2026."""
    with gzip.open(FIXTURES / name, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def test_router_is_picked_by_straight_line_distance(settings: Settings) -> None:
    assert choose_provider(LA, PHOENIX) == "valhalla"
    assert choose_provider(LA, NEW_YORK) == "osrm"
    settings.VALHALLA_MAX_STRAIGHT_LINE_MILES = 300
    assert choose_provider(LA, PHOENIX) == "osrm"


@respx.mock
def test_valhalla_truck_route_then_cache() -> None:
    call = respx.post(VALHALLA).mock(
        return_value=httpx.Response(200, json=fixture("valhalla_la_phoenix.json.gz"))
    )
    with outbound.tracking() as meta:
        route = get_route(LA, PHOENIX)
    assert (route.provider, route.profile) == ("valhalla", "truck")
    assert route.distance_miles == pytest.approx(374.27, abs=0.01)
    assert route.duration_hours == pytest.approx(6.4, abs=0.01)
    points = route.points()
    assert points[0] == pytest.approx(LA, abs=0.01)
    assert points[-1] == pytest.approx(PHOENIX, abs=0.01)
    assert meta.external_calls == {"valhalla": 1}
    body = json.loads(call.calls.last.request.content)
    assert (body["costing"], body["units"], body["shape_format"]) == ("truck", "miles", "polyline6")

    with outbound.tracking() as meta:
        assert get_route(LA, PHOENIX) == route
    assert meta.external_calls == {}
    assert meta.cache == {"route": "hit"}


@respx.mock
def test_osrm_for_coast_to_coast() -> None:
    call = respx.get(url__startswith=OSRM).mock(
        return_value=httpx.Response(200, json=fixture("osrm_la_ny.json.gz"))
    )
    with outbound.tracking() as meta:
        route = get_route(LA, NEW_YORK)
    assert (route.provider, route.profile) == ("osrm", "car")
    assert route.distance_miles == pytest.approx(2793.7, abs=0.1)
    assert len(route.points()) > 10_000
    assert meta.external_calls == {"osrm": 1}
    url = call.calls.last.request.url
    assert url.path.endswith("-118.243700,34.052200;-74.006000,40.712800")
    assert url.params["overview"] == "full"


@respx.mock
def test_valhalla_errors() -> None:
    respx.post(VALHALLA).mock(
        side_effect=[
            httpx.Response(400, json={"error_code": 442, "error": "No path could be found"}),
            httpx.Response(400, json=fixture("valhalla_kc_980.json.gz")),
        ]
    )
    with pytest.raises(NoRouteError, match="No path"):
        get_route(LA, PHOENIX)
    with pytest.raises(outbound.UpstreamError, match="max distance limit"):
        get_route(LA, (33.45, -112.07))


@respx.mock
def test_osrm_errors() -> None:
    respx.get(url__startswith=OSRM).mock(
        side_effect=[
            httpx.Response(400, json={"code": "NoRoute", "message": "Impossible route"}),
            httpx.Response(503, json={"code": "Busy"}),
        ]
    )
    with pytest.raises(NoRouteError, match="Impossible"):
        get_route(LA, NEW_YORK)
    with pytest.raises(outbound.UpstreamError, match="HTTP 503"):
        get_route(LA, (40.71, -74.0))
