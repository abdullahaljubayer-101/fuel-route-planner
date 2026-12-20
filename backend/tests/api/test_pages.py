"""The map page, the health check and the API docs."""

from pathlib import Path

import httpx
import pytest
import respx
from django.core.management import call_command
from rest_framework.test import APIClient

from tests.services.test_routing import OSRM, fixture


@respx.mock
def test_map_page_rebuilds_the_plan_with_the_cached_route(api: APIClient) -> None:
    router = respx.get(url__startswith=OSRM).mock(
        return_value=httpx.Response(200, json=fixture("osrm_la_ny.json.gz"))
    )
    plan = api.post(
        "/api/v1/route-plans/",
        {"start": "Los Angeles, CA", "finish": "New York, NY", "options": {"stop_cost_usd": 0}},
        format="json",
    ).json()
    page = api.get(plan["map_url"])
    assert page.status_code == 200
    html = page.content.decode()
    assert router.call_count == 1  # the map page used the cached route
    assert 'id="plan-data"' in html
    assert "leaflet-1.9.4/leaflet.js" in html
    assert "/api/static/" in html
    assert plan["fuel_stops"][-1]["name"] in html
    assert f"{len(plan['fuel_stops'])}</dd>" in html
    assert "Route: OSRM, car profile." in html


def test_map_page_errors_are_plain_pages(api: APIClient) -> None:
    missing = api.get("/api/v1/route-plans/map/", {"start": "Tulsa, OK"})
    assert missing.status_code == 400
    assert "finish: This field is required." in missing.content.decode()
    same = api.get("/api/v1/route-plans/map/", {"start": "Tulsa, OK", "finish": "Tulsa, OK"})
    assert same.status_code == 422
    assert "Start and finish are the same place." in same.content.decode()


def test_health(api: APIClient) -> None:
    response = api.get("/api/v1/health/")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["stops"]["loaded"] == 6626
    assert 0 < body["stops"]["plannable"] <= body["stops"]["loaded"]
    assert len(body["stops"]["data_version"]) == 12
    assert body["cache"] == "LocMemCache"


def test_openapi_schema_builds_without_warnings(tmp_path: Path) -> None:
    out = tmp_path / "schema.yml"
    call_command("spectacular", "--fail-on-warn", "--file", str(out))
    schema = out.read_text()
    assert "/api/v1/route-plans/" in schema
    assert "Location:" in schema


@pytest.mark.parametrize("url", ["/api/schema/", "/api/docs/"])
def test_docs(api: APIClient, url: str) -> None:
    assert api.get(url).status_code == 200


def test_home_points_to_the_docs(api: APIClient) -> None:
    response = api.get("/")
    assert response.status_code == 302
    assert response["Location"] == "/api/docs/"


def test_leaflet_is_served_locally(api: APIClient) -> None:
    response = api.get("/api/static/routeplanner/vendor/leaflet-1.9.4/leaflet.js")
    assert response.status_code == 200
    assert b"Leaflet" in b"".join(response.streaming_content)  # type: ignore[attr-defined]
    response.close()
