"""Plan one trip from the command line and print the fuel stops, totals and timings."""

import json
from argparse import ArgumentParser
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from routeplanner.services import outbound
from routeplanner.services.geocoding import LocationError
from routeplanner.services.outbound import UpstreamError
from routeplanner.services.planner import (
    DEFAULT_STOP_COST_USD,
    FuelGapError,
    PlanOptions,
    SamePlaceError,
    plan_trip,
)
from routeplanner.services.routing import NoRouteError


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("start")
        parser.add_argument("finish")
        parser.add_argument("--start-fuel-fraction", type=float, default=1.0)
        parser.add_argument("--end-fuel-fraction", type=float, default=0.0)
        parser.add_argument("--max-offroute-miles", type=float, default=2.0)
        parser.add_argument("--count-detour", action="store_true")
        parser.add_argument("--stop-cost-usd", type=float, default=DEFAULT_STOP_COST_USD)
        parser.add_argument("--json", action="store_true", help="Print one JSON object.")

    def handle(self, *args: Any, **opts: Any) -> None:  # noqa: ANN401 (Django signature)
        options = PlanOptions(
            start_fuel_fraction=opts["start_fuel_fraction"],
            end_fuel_fraction=opts["end_fuel_fraction"],
            max_offroute_miles=opts["max_offroute_miles"],
            count_detour=opts["count_detour"],
            stop_cost_usd=opts["stop_cost_usd"],
        )
        with outbound.tracking() as meta:
            try:
                with meta.stage("total_ms"):
                    plan = plan_trip(opts["start"], opts["finish"], options)
            except (
                LocationError,
                SamePlaceError,
                FuelGapError,
                NoRouteError,
                UpstreamError,
            ) as err:
                raise CommandError(str(err)) from err
        summary: dict[str, Any] = {
            "start": plan.start.label,
            "finish": plan.finish.label,
            "provider": f"{plan.route.provider}/{plan.route.profile}",
            "distance_miles": round(plan.route.distance_miles, 1),
            "duration_hours": round(plan.route.duration_hours, 2),
            "candidate_stops": plan.candidates,
            "fuel_stops": [
                {
                    "sequence": f.sequence,
                    "opis_id": f.route_stop.stop.opis_id,
                    "name": f.route_stop.stop.name,
                    "city": f.route_stop.stop.city,
                    "state": f.route_stop.stop.state,
                    "precision": f.route_stop.stop.precision,
                    "price": f.route_stop.stop.price,
                    "route_mile": round(f.route_stop.route_mile, 1),
                    "off_route_miles": round(f.route_stop.off_route_miles, 2),
                    "gallons": f.gallons,
                    "cost_usd": f.cost_usd,
                }
                for f in plan.fuel_stops
            ],
            "gallons_used": plan.gallons_used,
            "gallons_purchased": plan.gallons_purchased,
            "fuel_cost_usd": plan.fuel_cost_usd,
            "external_calls": dict(meta.external_calls),
            "cache": meta.cache,
            "timings_ms": meta.timings_ms,
        }
        if opts["json"]:
            self.stdout.write(json.dumps(summary))
            return
        self.stdout.write(
            f"{summary['start']} -> {summary['finish']}: {summary['distance_miles']} mi, "
            f"{summary['duration_hours']} h ({summary['provider']}), "
            f"{plan.candidates} stops near the route"
        )
        for stop in summary["fuel_stops"]:
            self.stdout.write(
                f"  {stop['sequence']}. mile {stop['route_mile']:>7}  {stop['name']}, "
                f"{stop['city']} {stop['state']}  ${stop['price']:.3f}  "
                f"{stop['gallons']:.1f} gal  ${stop['cost_usd']:.2f}"
            )
        self.stdout.write(
            f"Fuel used {plan.gallons_used:.1f} gal, bought {plan.gallons_purchased:.1f} gal, "
            f"cost ${plan.fuel_cost_usd:.2f}. Outside calls: {dict(meta.external_calls)}. "
            f"Timings (ms): {meta.timings_ms}"
        )
