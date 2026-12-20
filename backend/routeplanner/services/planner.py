"""A whole trip: geocode, route, find the stops along it and buy fuel as cheaply as possible.

This is the only module that ties the others together; each step is timed in the request meta.
"""

from dataclasses import dataclass, field

import numpy as np
from django.conf import settings

from routeplanner.services import outbound
from routeplanner.services.corridor import RouteStop, stops_along_route
from routeplanner.services.fuel_plan import (
    GapReason,
    NoFeasiblePlan,
    Station,
    plan_greedy,
    plan_with_detours,
)
from routeplanner.services.geo import FloatArray, haversine_miles, segment_miles
from routeplanner.services.geocoding import GeoPoint, geocode
from routeplanner.services.routing import Route, get_route
from routeplanner.services.stops import get_catalog

SAME_PLACE_MILES = 0.1
DEFAULT_STOP_COST_USD = 10.0


class SamePlaceError(Exception):
    """Start and finish are the same place (HTTP 422)."""


class FuelGapError(Exception):
    """No fuel plan exists for this route and these options (HTTP 422). The message says where."""

    def __init__(
        self,
        reason: GapReason,
        start_mile: float,
        end_mile: float,
        near: tuple[float, float],
        options: "PlanOptions",
    ) -> None:
        self.reason = reason
        self.start_mile = round(start_mile, 1)
        self.end_mile = round(end_mile, 1)
        self.near = (round(near[0], 4), round(near[1], 4))
        tank = settings.VEHICLE_RANGE_MILES
        where = f"near {self.near[0]}, {self.near[1]}"
        if reason == "start_fuel":
            reach = options.start_fuel_fraction * tank
            message = (
                f"The starting fuel lasts {reach:.0f} miles, but the first usable fuel stop is "
                f"at mile {self.end_mile} of the route. Start with more fuel."
            )
        elif reason == "end_fuel":
            keep = options.end_fuel_fraction * tank
            message = (
                f"The last usable fuel stop is at mile {self.start_mile} ({where}). From there "
                f"the truck cannot reach the finish with {keep:.0f} miles of fuel left. "
                "Ask for less fuel at the finish."
            )
        elif reason == "detour":
            message = (
                "With the detour miles to each fuel stop counted, no plan reaches the finish. "
                "Try count_detour=false or more starting fuel."
            )
        else:
            message = (
                f"No usable fuel stop between mile {self.start_mile} and mile {self.end_mile} "
                f"of the route ({self.end_mile - self.start_mile:.0f} miles; one tank lasts "
                f"{tank:.0f}). The gap starts {where}."
            )
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class PlanOptions:
    start_fuel_fraction: float = 1.0
    end_fuel_fraction: float = 0.0
    max_offroute_miles: float = 2.0
    count_detour: bool = False
    # The time cost of one fuel stop, in dollars. It steers the plan away from stopping for a
    # few cents of saving; it is not fuel money and is not added to fuel_cost_usd. 0 gives the
    # strictly cheapest plan.
    stop_cost_usd: float = DEFAULT_STOP_COST_USD


@dataclass(frozen=True, slots=True)
class FuelStop:
    sequence: int
    route_stop: RouteStop
    gallons: float
    cost_usd: float


@dataclass(frozen=True, slots=True)
class TripPlan:
    start: GeoPoint
    finish: GeoPoint
    route: Route
    points: FloatArray
    options: PlanOptions
    fuel_stops: list[FuelStop]
    candidates: int
    gallons_used: float
    gallons_purchased: float
    fuel_cost_usd: float
    assumptions: dict[str, object] = field(default_factory=dict)


def _point_at_mile(points: FloatArray, route_miles: float, mile: float) -> tuple[float, float]:
    cumulative = np.concatenate(([0.0], np.cumsum(segment_miles(points))))
    scaled = mile * cumulative[-1] / route_miles if route_miles else 0.0
    lat = float(np.interp(scaled, cumulative, points[:, 0]))
    lon = float(np.interp(scaled, cumulative, points[:, 1]))
    return lat, lon


def plan_trip(start_text: str, finish_text: str, options: PlanOptions) -> TripPlan:
    meta = outbound.current_meta()
    with meta.stage("geocode_ms"):
        start = geocode(start_text)
        finish = geocode(finish_text)
    if haversine_miles(start.lat, start.lon, finish.lat, finish.lon) < SAME_PLACE_MILES:
        raise SamePlaceError("Start and finish are the same place.")
    with meta.stage("route_ms"):
        route = get_route((start.lat, start.lon), (finish.lat, finish.lon))
    with meta.stage("decode_ms"):
        points = route.points()
    with meta.stage("stops_near_route_ms"):
        nearby = stops_along_route(
            points,
            route.distance_miles,
            get_catalog(),
            options.max_offroute_miles,
            settings.MAX_STOP_UNCERTAINTY_MILES,
        )
    tank = settings.VEHICLE_RANGE_MILES
    mpg = settings.VEHICLE_MPG
    with meta.stage("fuel_plan_ms"):
        stations = [
            Station(
                rs.route_mile, rs.stop.price, rs.off_route_miles if options.count_detour else 0.0
            )
            for rs in nearby
        ]
        args = (
            stations,
            route.distance_miles,
            tank,
            options.start_fuel_fraction * tank,
            options.end_fuel_fraction * tank,
        )
        try:
            if options.count_detour or options.stop_cost_usd > 0:
                # Plan costs are in price x miles; a dollar is mpg of those units.
                plan = plan_with_detours(*args, stop_cost=options.stop_cost_usd * mpg)
            else:
                plan = plan_greedy(*args)
        except NoFeasiblePlan as gap:
            near = _point_at_mile(points, route.distance_miles, gap.gap_start_mile)
            raise FuelGapError(
                gap.reason, gap.gap_start_mile, gap.gap_end_mile, near, options
            ) from gap
    fuel_stops = []
    for sequence, purchase in enumerate(plan.purchases, start=1):
        route_stop = nearby[purchase.station]
        gallons = purchase.fuel_miles / mpg
        fuel_stops.append(
            FuelStop(
                sequence, route_stop, round(gallons, 3), round(gallons * route_stop.stop.price, 2)
            )
        )
    return TripPlan(
        start=start,
        finish=finish,
        route=route,
        points=points,
        options=options,
        fuel_stops=fuel_stops,
        candidates=len(nearby),
        gallons_used=round(plan.fuel_used_miles / mpg, 3),
        gallons_purchased=round(sum(f.gallons for f in fuel_stops), 3),
        fuel_cost_usd=round(sum(f.cost_usd for f in fuel_stops), 2),
        assumptions={
            "tank_range_miles": tank,
            "miles_per_gallon": mpg,
            "start_fuel_gallons": round(options.start_fuel_fraction * tank / mpg, 3),
            "end_fuel_gallons": round(options.end_fuel_fraction * tank / mpg, 3),
            "max_offroute_miles": options.max_offroute_miles,
            "count_detour": options.count_detour,
            "stop_cost_usd": options.stop_cost_usd,
            "stop_cost_note": (
                "The time cost of each fuel stop, used only to choose stops. It is not part of "
                "fuel_cost_usd. stop_cost_usd=0 gives the strictly cheapest fuel plan."
            ),
            "max_stop_uncertainty_miles": settings.MAX_STOP_UNCERTAINTY_MILES,
            "prices": "From the provided CSV; one price per station (median of duplicates).",
        },
    )
