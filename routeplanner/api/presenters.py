"""Turn a planned trip into the JSON the API returns (and the map page draws)."""

import hashlib
import json
from dataclasses import asdict
from typing import Any
from urllib.parse import urlencode

from django.core.cache import cache

from routeplanner.services.geo import simplify
from routeplanner.services.geocoding import GeoPoint
from routeplanner.services.outbound import RequestMeta
from routeplanner.services.planner import FuelStop, PlanOptions, TripPlan
from routeplanner.services.stops import catalog_version

# The route line in the response is simplified to about 50 m; the full line is only used to
# find the stops. That keeps a coast-to-coast response small.
ROUTE_SIMPLIFY_MILES = 0.03
COORD_DECIMALS = 5
DEFAULT_OPTIONS = PlanOptions()
ROUTE_LINE_CACHE_SECONDS = 7 * 24 * 3600

ATTRIBUTION_OSM = "Map and road data © OpenStreetMap contributors, ODbL"
ATTRIBUTION_ROUTER = {
    "valhalla": "Routing by Valhalla on the FOSSGIS public server",
    "osrm": "Routing by the OSRM demo server",
}
ATTRIBUTION_NOMINATIM = "Search by Nominatim"


def plan_id_for(start: str, finish: str, options: PlanOptions) -> str:
    """The same request on the same stop data always gets the same id (and map link)."""
    key = {
        "start": start.casefold(),
        "finish": finish.casefold(),
        "options": asdict(options),
        "data": catalog_version(),
    }
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode())
    return digest.hexdigest()[:16]


def _location(point: GeoPoint) -> dict[str, Any]:
    return {
        "query": point.query,
        "label": point.label,
        "lat": round(point.lat, COORD_DECIMALS),
        "lon": round(point.lon, COORD_DECIMALS),
        "source": point.source,
    }


def _fuel_stop(fuel_stop: FuelStop) -> dict[str, Any]:
    route_stop = fuel_stop.route_stop
    stop = route_stop.stop
    return {
        "sequence": fuel_stop.sequence,
        "opis_id": stop.opis_id,
        "name": stop.name,
        "address": stop.address,
        "city": stop.city,
        "state": stop.state,
        "lat": round(stop.lat, COORD_DECIMALS),
        "lon": round(stop.lon, COORD_DECIMALS),
        "location_precision": stop.precision,
        "location_uncertainty_miles": round(stop.uncertainty_miles, 2),
        "price_per_gallon": stop.price,
        "route_mile": round(route_stop.route_mile, 1),
        "off_route_miles": round(route_stop.off_route_miles, 2),
        "gallons": round(fuel_stop.gallons, 2),
        "cost_usd": fuel_stop.cost_usd,
    }


def _point_feature(lat: float, lon: float, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": properties,
    }


def _route_line(plan: TripPlan) -> list[list[float]]:
    """The simplified route as GeoJSON [lon, lat] pairs. Simplifying a coast-to-coast route
    takes about 45 ms, so the result is cached with the same lifetime as the route."""
    digest = hashlib.sha256(plan.route.polyline6.encode()).hexdigest()
    key = f"route-line:v1:{ROUTE_SIMPLIFY_MILES}:{digest}"
    line: list[list[float]] | None = cache.get(key)
    if line is None:
        simple = simplify(plan.points, ROUTE_SIMPLIFY_MILES).round(COORD_DECIMALS)
        line = simple[:, ::-1].tolist()
        cache.set(key, line, ROUTE_LINE_CACHE_SECONDS)
    return line


def _geojson(plan: TripPlan, stops: list[dict[str, Any]]) -> dict[str, Any]:
    route = {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": _route_line(plan)},
        "properties": {
            "role": "route",
            "provider": plan.route.provider,
            "profile": plan.route.profile,
            "distance_miles": round(plan.route.distance_miles, 1),
        },
    }
    ends = [
        _point_feature(
            round(point.lat, COORD_DECIMALS),
            round(point.lon, COORD_DECIMALS),
            {"role": role, "label": point.label},
        )
        for role, point in (("start", plan.start), ("finish", plan.finish))
    ]
    fuel = [
        _point_feature(
            stop["lat"],
            stop["lon"],
            {
                "role": "fuel_stop",
                "sequence": stop["sequence"],
                "name": stop["name"],
                "city": stop["city"],
                "state": stop["state"],
                "price_per_gallon": stop["price_per_gallon"],
                "route_mile": stop["route_mile"],
                "gallons": stop["gallons"],
                "cost_usd": stop["cost_usd"],
            },
        )
        for stop in stops
    ]
    return {"type": "FeatureCollection", "features": [route, *ends, *fuel]}


def plan_query(start: str, finish: str, options: PlanOptions) -> str:
    """The request as query parameters, leaving out options at their default. Links built from
    it (the map page, the app's share links) rebuild the same plan on any server copy."""
    params: dict[str, str] = {"start": start, "finish": finish}
    for name, value in asdict(options).items():
        if value != getattr(DEFAULT_OPTIONS, name):
            params[name] = (
                ("true" if value else "false") if isinstance(value, bool) else f"{value:g}"
            )
    return urlencode(params)


def plan_body(plan: TripPlan, plan_id: str, map_url: str, query: str) -> dict[str, Any]:
    """Everything about the plan itself; the same for every request that asks for it."""
    stops = [_fuel_stop(fuel_stop) for fuel_stop in plan.fuel_stops]
    attribution = [ATTRIBUTION_ROUTER[plan.route.provider], ATTRIBUTION_OSM]
    if "nominatim" in {plan.start.source, plan.finish.source}:
        attribution.append(ATTRIBUTION_NOMINATIM)
    return {
        "plan_id": plan_id,
        "map_url": map_url,
        "query": query,
        "start": _location(plan.start),
        "finish": _location(plan.finish),
        "route": {
            "distance_miles": round(plan.route.distance_miles, 1),
            "duration_hours": round(plan.route.duration_hours, 2),
            "provider": plan.route.provider,
            "profile": plan.route.profile,
        },
        "fuel_stops": stops,
        "totals": {
            "distance_miles": round(plan.route.distance_miles, 1),
            "gallons_used": round(plan.gallons_used, 2),
            "gallons_purchased": round(plan.gallons_purchased, 2),
            "fuel_cost_usd": plan.fuel_cost_usd,
            "stops": len(stops),
            "candidate_stops": plan.candidates,
        },
        "assumptions": plan.assumptions,
        "geojson": _geojson(plan, stops),
        "attribution": attribution,
    }


def meta_body(meta: RequestMeta, total_ms: float) -> dict[str, Any]:
    """What this one request cost: outside calls, cache use and time per stage."""
    calls = dict(sorted(meta.external_calls.items()))
    timings = {**meta.timings_ms, "total_ms": round(total_ms, 2)}
    return {
        "external_calls": {**calls, "total": sum(calls.values())},
        "cache": dict(sorted(meta.cache.items())),
        "timings_ms": timings,
        "outside_services_ms": round(meta.external_ms, 2),
        "our_side_ms": round(max(total_ms - meta.external_ms, 0.0), 2),
    }
