"""HTTP endpoints. They validate input, call the planner and shape the answer; nothing else."""

import time

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from routeplanner.api.errors import PLANNING_ERRORS, planning_error
from routeplanner.api.presenters import meta_body, plan_body, plan_id_for
from routeplanner.api.serializers import (
    ErrorOut,
    RoutePlanQuerySerializer,
    RoutePlanRequestSerializer,
    RoutePlanResponseSerializer,
)
from routeplanner.services import outbound
from routeplanner.services.planner import PlanOptions, plan_trip
from routeplanner.services.stops import catalog_version, get_catalog

PLAN_CACHE_SECONDS = 24 * 3600
PLAN_OPTION_NAMES = (
    "start_fuel_fraction",
    "end_fuel_fraction",
    "max_offroute_miles",
    "count_detour",
    "stop_cost_usd",
)


def plan_cache_key(plan_id: str) -> str:
    return f"plan:v1:{plan_id}"


ERROR_RESPONSES = {
    400: OpenApiResponse(ErrorOut, description="The request is not valid (see details.fields)."),
    422: OpenApiResponse(
        ErrorOut,
        description=(
            "The trip cannot be planned: a place was not found or is outside the USA, start "
            "and finish are the same, there is no road route, or no fuel plan exists (for "
            "example a stretch longer than one tank with no fuel stop)."
        ),
    ),
    502: OpenApiResponse(ErrorOut, description="An outside service (geocoder, router) failed."),
    504: OpenApiResponse(ErrorOut, description="An outside service did not answer in time."),
}

POST_EXAMPLES = [
    OpenApiExample(
        "Los Angeles to New York",
        value={"start": "Los Angeles, CA", "finish": "New York, NY"},
        request_only=True,
    ),
    OpenApiExample(
        "Coordinates, strictly cheapest, nearly empty start",
        value={
            "start": {"lat": 32.7767, "lon": -96.797},
            "finish": "Denver, CO",
            "options": {"start_fuel_fraction": 0.05, "stop_cost_usd": 0},
        },
        request_only=True,
    ),
]


class RoutePlanView(APIView):
    """Plan a route and the cheapest fuel stops along it."""

    @extend_schema(
        summary="Plan a route and its fuel stops",
        request=RoutePlanRequestSerializer,
        responses={200: RoutePlanResponseSerializer, **ERROR_RESPONSES},
        examples=POST_EXAMPLES,
    )
    def post(self, request: Request) -> Response:
        started = time.perf_counter()
        serializer = RoutePlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        options = PlanOptions(**data.get("options", {}))
        return self._plan(request, data["start"], data["finish"], options, started)

    @extend_schema(
        summary="The same plan, from query parameters (handy in a browser)",
        parameters=[RoutePlanQuerySerializer],
        responses={200: RoutePlanResponseSerializer, **ERROR_RESPONSES},
    )
    def get(self, request: Request) -> Response:
        started = time.perf_counter()
        serializer = RoutePlanQuerySerializer(data=request.query_params.dict())
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        options = PlanOptions(**{name: data[name] for name in PLAN_OPTION_NAMES})
        return self._plan(request, data["start"], data["finish"], options, started)

    def _plan(
        self, request: Request, start: str, finish: str, options: PlanOptions, started: float
    ) -> Response:
        with outbound.tracking() as meta:
            try:
                plan = plan_trip(start, finish, options)
            except PLANNING_ERRORS as exc:
                status_code, body = planning_error(exc)
                body["meta"] = meta_body(meta, (time.perf_counter() - started) * 1000)
                return Response(body, status=status_code)
            with meta.stage("response_ms"):
                plan_id = plan_id_for(start, finish, options)
                map_url = request.build_absolute_uri(
                    reverse("route-plan-map", kwargs={"plan_id": plan_id})
                )
                body = plan_body(plan, plan_id, map_url)
                cache.set(plan_cache_key(plan_id), body, PLAN_CACHE_SECONDS)
        meta_out = meta_body(meta, (time.perf_counter() - started) * 1000)
        response = Response({**body, "meta": meta_out})
        response["Server-Timing"] = ", ".join(
            f"{name.removesuffix('_ms')};dur={value}"
            for name, value in meta_out["timings_ms"].items()
        )
        return response


class HealthView(APIView):
    """Is the service up, and is the stop data loaded? Makes no outside call."""

    @extend_schema(summary="Health check", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        catalog = get_catalog()
        return Response(
            {
                "status": "ok",
                "stops": {
                    "loaded": len(catalog),
                    "plannable": int(catalog.plannable.sum()),
                    "data_version": catalog_version(),
                },
                "geocoder": settings.GEOCODER,
                "vehicle": {
                    "range_miles": settings.VEHICLE_RANGE_MILES,
                    "miles_per_gallon": settings.VEHICLE_MPG,
                },
            }
        )


def route_plan_map(request: HttpRequest, plan_id: str) -> HttpResponse:
    """A Leaflet page for a plan made earlier. It reads the stored plan: no outside call."""
    body = cache.get(plan_cache_key(plan_id))
    if body is None:
        return render(request, "routeplanner/map_missing.html", status=404)
    return render(request, "routeplanner/map.html", {"plan": body})
