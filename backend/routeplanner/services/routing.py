"""One routing call per trip, to the router that can take it.

Valhalla's public server routes trucks but refuses trips whose straight-line length is over
1,500 km, so the router is picked before the call: Valhalla (truck) below
VALHALLA_MAX_STRAIGHT_LINE_MILES, OSRM's demo server (car, no truck profile) above. That keeps
every trip to exactly one call. Results are cached by rounded coordinates.
"""

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from django.conf import settings
from django.core.cache import cache as django_cache

from routeplanner.services import outbound
from routeplanner.services.geo import FloatArray, decode_polyline, haversine_miles

Provider = Literal["valhalla", "osrm"]
ROUTE_CACHE_SECONDS = 7 * 24 * 3600
METERS_PER_MILE = 1609.344
ROUTING_THROTTLE = outbound.Throttle("routing", interval=1.0)

# Valhalla error codes that mean "there is no road route", not "the server failed".
_VALHALLA_NO_ROUTE = {170, 171, 442, 443}


class NoRouteError(Exception):
    """The router found no driving route between the two points (HTTP 422)."""


@dataclass(frozen=True, slots=True)
class Route:
    provider: Provider
    profile: str
    distance_miles: float
    duration_hours: float
    polyline6: str

    def points(self) -> FloatArray:
        return decode_polyline(self.polyline6, precision=6)


def choose_provider(start: tuple[float, float], finish: tuple[float, float]) -> Provider:
    straight = haversine_miles(*start, *finish)
    return "valhalla" if straight < settings.VALHALLA_MAX_STRAIGHT_LINE_MILES else "osrm"


def _valhalla(start: tuple[float, float], finish: tuple[float, float]) -> Route:
    body = {
        "locations": [{"lat": start[0], "lon": start[1]}, {"lat": finish[0], "lon": finish[1]}],
        "costing": "truck",
        "units": "miles",
        "directions_type": "none",
        "shape_format": "polyline6",
    }
    status, data = outbound.call_json(
        "valhalla", "POST", f"{settings.VALHALLA_URL}/route", body=body, throttle=ROUTING_THROTTLE
    )
    if status == 200 and isinstance(data, dict) and "trip" in data:
        trip = data["trip"]
        return Route(
            provider="valhalla",
            profile="truck",
            distance_miles=float(trip["summary"]["length"]),
            duration_hours=float(trip["summary"]["time"]) / 3600,
            polyline6=str(trip["legs"][0]["shape"]),
        )
    error = data if isinstance(data, dict) else {}
    if error.get("error_code") in _VALHALLA_NO_ROUTE:
        raise NoRouteError(str(error.get("error", "No route found.")))
    raise outbound.UpstreamError("valhalla", f"HTTP {status}: {error.get('error', 'no trip')}")


def _osrm(start: tuple[float, float], finish: tuple[float, float]) -> Route:
    coords = f"{start[1]:.6f},{start[0]:.6f};{finish[1]:.6f},{finish[0]:.6f}"
    status, data = outbound.call_json(
        "osrm",
        "GET",
        f"{settings.OSRM_URL}/route/v1/driving/{coords}",
        params={"overview": "full", "geometries": "polyline6", "steps": "false"},
        throttle=ROUTING_THROTTLE,
    )
    body: dict[str, Any] = data if isinstance(data, dict) else {}
    if status == 200 and body.get("code") == "Ok" and body.get("routes"):
        route = body["routes"][0]
        return Route(
            provider="osrm",
            profile="car",
            distance_miles=float(route["distance"]) / METERS_PER_MILE,
            duration_hours=float(route["duration"]) / 3600,
            polyline6=str(route["geometry"]),
        )
    if body.get("code") in {"NoRoute", "NoSegment"}:
        raise NoRouteError(str(body.get("message", "No route found.")))
    raise outbound.UpstreamError("osrm", f"HTTP {status}: {body.get('code', 'no route')}")


def get_route(start: tuple[float, float], finish: tuple[float, float]) -> Route:
    """The driving route from start to finish (one outside call, or none when cached)."""
    provider = choose_provider(start, finish)
    rounded = np.round([*start, *finish], 5).tolist()
    key = f"route:v1:{provider}:" + ",".join(f"{v:.5f}" for v in rounded)
    meta = outbound.current_meta()
    cached = django_cache.get(key)
    if cached is not None:
        meta.cache["route"] = "hit"
        return Route(**cached)
    meta.cache["route"] = "miss"
    route = _valhalla(start, finish) if provider == "valhalla" else _osrm(start, finish)
    django_cache.set(
        key,
        {
            "provider": route.provider,
            "profile": route.profile,
            "distance_miles": route.distance_miles,
            "duration_hours": route.duration_hours,
            "polyline6": route.polyline6,
        },
        ROUTE_CACHE_SECONDS,
    )
    return route
