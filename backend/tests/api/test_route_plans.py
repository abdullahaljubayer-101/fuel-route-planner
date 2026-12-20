"""The route plan endpoint, end to end: real stop data, real saved router answers, no network."""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from pytest_django import Settings
from rest_framework.test import APIClient

from routeplanner.api import views
from routeplanner.services import planner
from routeplanner.services.routing import Route
from routeplanner.services.stops import load_catalog
from tests.services.test_geo import encode
from tests.services.test_routing import OSRM, VALHALLA, fixture

URL = "/api/v1/route-plans/"
LA_NY = {"start": "Los Angeles, CA", "finish": "New York, NY"}


@pytest.fixture
def osrm_la_ny() -> Iterator[respx.Route]:
    with respx.mock(assert_all_called=False) as mock:
        yield mock.get(url__startswith=OSRM).mock(
            return_value=httpx.Response(200, json=fixture("osrm_la_ny.json.gz"))
        )


@pytest.fixture
def valhalla_la_phoenix() -> Iterator[respx.Route]:
    with respx.mock(assert_all_called=False) as mock:
        yield mock.post(VALHALLA).mock(
            return_value=httpx.Response(200, json=fixture("valhalla_la_phoenix.json.gz"))
        )


def post(api: APIClient, body: Any) -> Any:
    return api.post(URL, body, format="json")


def test_coast_to_coast_plan(api: APIClient, osrm_la_ny: respx.Route) -> None:
    response = post(api, LA_NY)
    assert response.status_code == 200
    body = response.json()

    assert body["start"]["source"] == body["finish"]["source"] == "local"
    assert body["route"]["provider"] == "osrm"
    assert body["route"]["profile"] == "car"
    assert body["route"]["distance_miles"] == pytest.approx(2793.7, abs=0.5)

    stops = body["fuel_stops"]
    assert len(stops) == body["totals"]["stops"] > 0
    assert [s["sequence"] for s in stops] == list(range(1, len(stops) + 1))
    miles = [s["route_mile"] for s in stops]
    assert miles == sorted(miles)
    # Never more than one tank between fuel: start -> first stop -> ... -> finish.
    ends = [*miles, body["route"]["distance_miles"]]
    legs = [b - a for a, b in zip([0.0, *miles], ends, strict=True)]
    assert max(legs) <= 500
    for stop in stops:
        assert stop["cost_usd"] == pytest.approx(stop["gallons"] * stop["price_per_gallon"], 0.01)
        assert stop["off_route_miles"] - stop["location_uncertainty_miles"] <= 2
        assert stop["location_precision"] in {"exit", "place", "cousub", "gnis"}
    totals = body["totals"]
    assert totals["fuel_cost_usd"] == pytest.approx(sum(s["cost_usd"] for s in stops), abs=0.02)
    assert totals["gallons_purchased"] == pytest.approx(sum(s["gallons"] for s in stops), 0.01)
    # A full tank at the start covers the first 500 miles (50 gallons); nothing left at the end.
    assert totals["gallons_used"] == pytest.approx(body["route"]["distance_miles"] / 10, 0.01)
    assert totals["gallons_purchased"] == pytest.approx(totals["gallons_used"] - 50, abs=0.05)

    assert body["assumptions"]["stop_cost_usd"] == 10
    assert "Routing by the OSRM demo server" in body["attribution"]
    features = body["geojson"]["features"]
    roles = [f["properties"]["role"] for f in features]
    assert roles == ["route", "start", "finish"] + ["fuel_stop"] * len(stops)
    assert len(features[0]["geometry"]["coordinates"]) > 500
    # The simplified route keeps the response small.
    assert len(response.content) < 150_000

    meta = body["meta"]
    assert meta["external_calls"] == {"osrm": 1, "total": 1}
    assert meta["cache"] == {"route": "miss"}
    assert set(meta["timings_ms"]) >= {
        "geocode_ms",
        "route_ms",
        "stops_near_route_ms",
        "fuel_plan_ms",
        "response_ms",
        "total_ms",
    }
    assert meta["our_side_ms"] <= meta["timings_ms"]["total_ms"]
    assert "route;dur=" in response["Server-Timing"]
    assert body["query"] == "start=Los+Angeles%2C+CA&finish=New+York%2C+NY"
    assert body["map_url"] == f"http://testserver{URL}map/?{body['query']}"


def test_second_request_uses_the_cache_and_keeps_the_plan_id(
    api: APIClient, osrm_la_ny: respx.Route
) -> None:
    first = post(api, LA_NY).json()
    second = post(api, LA_NY).json()
    assert osrm_la_ny.call_count == 1
    assert second["meta"]["external_calls"] == {"total": 0}
    assert second["meta"]["cache"] == {"route": "hit"}
    assert second["plan_id"] == first["plan_id"]
    assert second["fuel_stops"] == first["fuel_stops"]


def test_get_gives_the_same_plan_as_post(api: APIClient, osrm_la_ny: respx.Route) -> None:
    posted = post(api, {**LA_NY, "options": {"stop_cost_usd": 0}}).json()
    got = api.get(URL, {**LA_NY, "stop_cost_usd": "0", "format": "json"})
    assert got.status_code == 200
    assert got.json()["plan_id"] == posted["plan_id"]
    assert got.json()["fuel_stops"] == posted["fuel_stops"]


def test_options_change_the_plan(api: APIClient, osrm_la_ny: respx.Route) -> None:
    default = post(api, LA_NY).json()
    cheapest = post(api, {**LA_NY, "options": {"stop_cost_usd": 0}}).json()
    half = post(api, {**LA_NY, "options": {"start_fuel_fraction": 0.5}}).json()
    assert cheapest["plan_id"] != default["plan_id"]
    assert cheapest["query"].endswith("&stop_cost_usd=0")
    assert cheapest["totals"]["stops"] > default["totals"]["stops"]
    assert cheapest["totals"]["fuel_cost_usd"] <= default["totals"]["fuel_cost_usd"]
    assert half["fuel_stops"][0]["route_mile"] <= 250
    assert half["totals"]["gallons_purchased"] == pytest.approx(
        half["totals"]["gallons_used"] - 25, abs=0.05
    )


def test_too_little_starting_fuel_is_explained(api: APIClient, osrm_la_ny: respx.Route) -> None:
    # Southern California has few stops in the list: the first is 227 miles out.
    response = post(api, {**LA_NY, "options": {"start_fuel_fraction": 0.05}})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "no_fuel_plan"
    assert error["details"]["reason"] == "start_fuel"
    assert error["message"].startswith("The starting fuel lasts 25 miles")


def test_short_truck_trip_with_coordinates(
    api: APIClient, valhalla_la_phoenix: respx.Route
) -> None:
    response = post(
        api,
        {"start": {"lat": 34.0522, "lon": -118.2437}, "finish": "33.4484,-112.0740"},
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["route"]["provider"], body["route"]["profile"]) == ("valhalla", "truck")
    assert body["start"]["source"] == body["finish"]["source"] == "coordinates"
    # About 370 miles: a full tank is enough, so no stop and no fuel bought.
    assert body["fuel_stops"] == []
    assert body["totals"]["fuel_cost_usd"] == 0
    assert body["meta"]["external_calls"] == {"total": 1, "valhalla": 1}


@respx.mock
def test_addresses_go_to_nominatim_and_are_credited(api: APIClient) -> None:
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "display_name": "Union Station, Los Angeles, California, United States",
                    "lat": "34.0562",
                    "lon": "-118.2365",
                    "address": {"country_code": "us"},
                }
            ],
        )
    )
    respx.post(VALHALLA).mock(
        return_value=httpx.Response(200, json=fixture("valhalla_la_phoenix.json.gz"))
    )
    response = post(api, {"start": "Union Station, Los Angeles", "finish": "Phoenix, AZ"})
    assert response.status_code == 200
    body = response.json()
    assert body["start"]["source"] == "nominatim"
    assert "Search by Nominatim" in body["attribution"]
    assert body["meta"]["external_calls"] == {"nominatim": 1, "total": 2, "valhalla": 1}


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"finish": "Dallas, TX"}, "start"),
        ({"start": "  ", "finish": "Dallas, TX"}, "start"),
        ({"start": "x" * 201, "finish": "Dallas, TX"}, "start"),
        ({"start": 42, "finish": "Dallas, TX"}, "start"),
        ({"start": {"lat": 1}, "finish": "Dallas, TX"}, "start"),
        ({"start": {"lat": True, "lon": 1}, "finish": "Dallas, TX"}, "start"),
        ({"start": {"lat": "1", "lon": 1}, "finish": "Dallas, TX"}, "start"),
        ({"start": {"lat": 91, "lon": 1}, "finish": "Dallas, TX"}, "start"),
        ({"start": "Tulsa, OK", "finish": "Dallas, TX", "speed": 1}, "speed"),
        ({"start": "Tulsa, OK", "finish": "Dallas, TX", "options": []}, "options"),
        ({"start": "Tulsa, OK", "finish": "Dallas, TX", "options": {"tank": 1}}, "options"),
        (
            {"start": "Tulsa, OK", "finish": "Dallas, TX", "options": {"start_fuel_fraction": 2}},
            "options",
        ),
        (
            {"start": "Tulsa, OK", "finish": "Dallas, TX", "options": {"stop_cost_usd": -1}},
            "options",
        ),
        (
            {"start": "Tulsa, OK", "finish": "Dallas, TX", "options": {"max_offroute_miles": 11}},
            "options",
        ),
        (
            {"start": "Tulsa, OK", "finish": "Dallas, TX", "options": {"stop_cost_usd": "nan"}},
            "options",
        ),
        (
            {"start": "Tulsa, OK", "finish": "Dallas, TX", "options": {"count_detour": "maybe"}},
            "options",
        ),
    ],
)
def test_invalid_requests_say_which_field(api: APIClient, body: Any, field: str) -> None:
    response = post(api, body)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert field in error["details"]["fields"]
    assert error["message"].startswith(field)


def test_get_ignores_tracking_parameters_on_shared_links(
    api: APIClient, osrm_la_ny: respx.Route
) -> None:
    extra = {"utm_source": "linkedin", "fbclid": "x", "_vercel_share": "y", "format": "json"}
    response = api.get(URL, {**LA_NY, **extra})
    assert response.status_code == 200


def test_get_needs_start_and_finish_and_known_parameters(api: APIClient) -> None:
    missing = api.get(URL, {"start": "Tulsa, OK", "format": "json"})
    assert missing.status_code == 400
    assert "finish" in missing.json()["error"]["details"]["fields"]
    unknown = api.get(URL, {"start": "Tulsa, OK", "finish": "Dallas, TX", "tank": "1"})
    assert unknown.status_code == 400
    assert "tank" in unknown.json()["error"]["details"]["fields"]


def test_body_must_be_a_json_object(api: APIClient) -> None:
    listed = post(api, [1, 2])
    assert listed.status_code == 400
    assert listed.json()["error"]["message"].startswith("Invalid data. Expected a dictionary")
    broken = api.post(URL, "{not json", content_type="application/json")
    assert broken.status_code == 400
    assert broken.json()["error"]["code"] == "parse_error"
    form = api.post(URL, "start=a", content_type="application/x-www-form-urlencoded")
    assert form.status_code == 415
    assert form.json()["error"]["code"] == "unsupported_media_type"
    assert api.delete(URL).status_code == 405


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"start": "Tulsa, OK", "finish": "Tulsa, Oklahoma"}, "same_place"),
        ({"start": "19.4326,-99.1332", "finish": "Dallas, TX"}, "outside_usa"),
        ({"start": "Tulsa, OK", "finish": "Nowhereville, ZZ"}, "location_not_found"),
    ],
)
def test_places_that_cannot_be_planned(
    api: APIClient,
    settings: Settings,
    body: Any,
    code: str,
) -> None:
    settings.GEOCODER = "none"  # nothing may leave the machine
    response = post(api, body)
    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == code
    assert payload["meta"]["external_calls"] == {"total": 0}


def test_a_long_gap_says_where(
    api: APIClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    # A 1,000-mile route due north from Texas with no fuel stop on it at all.
    path = tmp_path / "stops.csv"
    path.write_text(
        "opis_id,name,address,city,state,price,lat,lon,precision,uncertainty_miles\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(planner, "get_catalog", lambda: load_catalog(path))
    line = encode([(30.0 + i * 0.5, -100.0) for i in range(30)])
    route = Route("valhalla", "truck", 1000.0, 18.0, line)
    monkeypatch.setattr(planner, "get_route", lambda start, finish: route)
    response = post(api, {"start": "30,-100", "finish": "44.5,-100"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "no_fuel_plan"
    assert error["details"]["reason"] == "gap"
    assert error["details"]["gap_start_mile"] == 0
    assert "No usable fuel stop between mile 0" in error["message"]
    assert set(error["details"]["near"]) == {"lat", "lon"}


@respx.mock
@pytest.mark.parametrize(
    ("answer", "status", "code"),
    [
        (httpx.Response(200, json={"code": "NoRoute", "message": "No route"}), 422, "no_route"),
        (httpx.Response(503, text="<html>down</html>"), 502, "upstream_error"),
        (httpx.ReadTimeout("slow"), 504, "upstream_timeout"),
    ],
)
def test_router_failures(api: APIClient, answer: Any, status: int, code: str) -> None:
    route = respx.get(url__startswith=OSRM)
    if isinstance(answer, Exception):
        route.mock(side_effect=answer)
    else:
        route.mock(return_value=answer)
    response = post(api, LA_NY)
    assert response.status_code == status
    payload = response.json()
    assert payload["error"]["code"] == code
    assert payload["meta"]["external_calls"] == {"osrm": 1, "total": 1}
    if status != 422:
        assert payload["error"]["details"] == {"service": "osrm"}


def test_unexpected_errors_are_a_plain_500(
    api: APIClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*args: Any) -> None:
        raise RuntimeError("secret internals")

    monkeypatch.setattr(views, "plan_trip", broken)
    response = post(api, LA_NY)
    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Something went wrong on our side."}
    }
    assert "secret internals" not in response.content.decode()
    assert "Unhandled error" in caplog.text


def test_the_response_is_plain_json(api: APIClient, osrm_la_ny: respx.Route) -> None:
    response = post(api, LA_NY)
    assert response["Content-Type"] == "application/json"
    json.loads(response.content)
