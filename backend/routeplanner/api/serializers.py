"""Request validation, and the response shapes used for the OpenAPI docs."""

import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, ClassVar

from drf_spectacular.utils import extend_schema_field, inline_serializer
from rest_framework import serializers

from routeplanner.services.planner import DEFAULT_STOP_COST_USD

if TYPE_CHECKING:  # django-stubs is a development dependency only
    from django_stubs_ext import StrOrPromise

MAX_LOCATION_LENGTH = 200


class StrictSerializer(serializers.Serializer[Any]):
    """Rejects fields it does not know, so a typo like 'start_fuel' is not silently ignored."""

    ignored_fields: frozenset[str] = frozenset()
    ignored_prefixes: tuple[str, ...] = ()

    def to_internal_value(self, data: Any) -> Any:  # noqa: ANN401 (DRF signature)
        if isinstance(data, Mapping):
            names = set(data) - set(self.fields) - self.ignored_fields
            unknown = sorted(n for n in names if not n.startswith(self.ignored_prefixes))
            if unknown:
                raise serializers.ValidationError({name: ["Unknown field."] for name in unknown})
        return super().to_internal_value(data)


@extend_schema_field(
    {
        "oneOf": [
            {"type": "string", "example": "Chicago, IL"},
            {
                "type": "object",
                "properties": {
                    "lat": {"type": "number", "example": 41.8781},
                    "lon": {"type": "number", "example": -87.6298},
                },
                "required": ["lat", "lon"],
            },
        ],
        "description": (
            "A US place: 'City, ST', an address, 'latitude,longitude', "
            'or {"lat": .., "lon": ..}.'
        ),
    }
)
class LocationField(serializers.Field[str, str, str, Any]):
    """A place as text, or coordinates. Coordinates become 'lat,lon' text, which the geocoder
    reads without any outside call."""

    default_error_messages: ClassVar[dict[str, "StrOrPromise"]] = {
        # Double braces: DRF formats these messages with str.format.
        "invalid": (
            'Use text like "Chicago, IL" or coordinates like {{"lat": 41.88, "lon": -87.63}}.'
        ),
        "blank": "This field may not be blank.",
        "too_long": f"Use at most {MAX_LOCATION_LENGTH} characters.",
        "keys": 'Coordinates need exactly two keys, "lat" and "lon".',
        "number": '"lat" and "lon" must be numbers.',
        "range": "Latitude must be between -90 and 90 and longitude between -180 and 180.",
    }

    def to_internal_value(self, data: Any) -> str:  # noqa: ANN401 (DRF signature)
        if isinstance(data, str):
            text = " ".join(data.split())
            if not text:
                self.fail("blank")
            if len(text) > MAX_LOCATION_LENGTH:
                self.fail("too_long")
            return text
        if not isinstance(data, Mapping):
            self.fail("invalid")
        if set(data) != {"lat", "lon"}:
            self.fail("keys")
        lat, lon = data["lat"], data["lon"]
        for value in (lat, lon):
            is_number = isinstance(value, int | float) and not isinstance(value, bool)
            if not is_number or not math.isfinite(value):
                self.fail("number")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            self.fail("range")
        return f"{lat:.6f},{lon:.6f}"

    def to_representation(self, value: str) -> str:
        return value


class PlanOptionsSerializer(StrictSerializer):
    start_fuel_fraction = serializers.FloatField(
        min_value=0.0,
        max_value=1.0,
        default=1.0,
        help_text="Fuel in the tank at the start, as a share of a full tank (1 = full).",
    )
    end_fuel_fraction = serializers.FloatField(
        min_value=0.0,
        max_value=1.0,
        default=0.0,
        help_text="Fuel that must be left at the finish, as a share of a full tank.",
    )
    max_offroute_miles = serializers.FloatField(
        min_value=0.0,
        max_value=10.0,
        default=2.0,
        help_text="How far from the route a fuel stop may be, in miles.",
    )
    count_detour = serializers.BooleanField(
        default=False,
        help_text="Count the miles to each stop and back (twice its distance off the route).",
    )
    stop_cost_usd = serializers.FloatField(
        min_value=0.0,
        max_value=1000.0,
        default=DEFAULT_STOP_COST_USD,
        help_text=(
            "The time cost of one fuel stop in dollars. Used only to choose stops; it is not "
            "added to the fuel cost. 0 gives the strictly cheapest plan."
        ),
    )


class RoutePlanRequestSerializer(StrictSerializer):
    start = LocationField()
    finish = LocationField()
    options = PlanOptionsSerializer(required=False)


class RoutePlanQuerySerializer(PlanOptionsSerializer):
    """The same request as query parameters: ?start=...&finish=...&stop_cost_usd=0"""

    # 'format' is DRF's own parameter (?format=json). Share links pick up tracking parameters
    # (utm_source, fbclid...) and hosting platforms add their own (_vercel_share): those are
    # ignored, so a shared link still opens. Any other unknown name is still a 400.
    ignored_fields = frozenset({"format", "fbclid", "gclid"})
    ignored_prefixes = ("utm_", "_")

    start = LocationField()
    finish = LocationField()


class PlaceQuerySerializer(StrictSerializer):
    ignored_fields = frozenset({"format"})

    q = serializers.CharField(max_length=100, help_text="What the user has typed so far.")
    limit = serializers.IntegerField(min_value=1, max_value=20, default=8)


# Built inline: "label" is also an attribute name on DRF serializers.
PlaceOut = inline_serializer(
    name="Place",
    many=True,
    fields={
        "label": serializers.CharField(help_text="Send this as start or finish: no outside call."),
        "name": serializers.CharField(),
        "state": serializers.CharField(),
        "lat": serializers.FloatField(),
        "lon": serializers.FloatField(),
        "radius_miles": serializers.FloatField(help_text="Size of the place, from its land area."),
    },
)


# --- Response shapes, for the OpenAPI docs only -----------------------------------------------


# Built inline: "label" and "source" are also attribute names on DRF serializers.
LocationOut = inline_serializer(
    name="Location",
    fields={
        "query": serializers.CharField(),
        "label": serializers.CharField(),
        "lat": serializers.FloatField(),
        "lon": serializers.FloatField(),
        "source": serializers.ChoiceField(["coordinates", "local", "nominatim"]),
    },
)


class RouteOut(serializers.Serializer[Any]):
    distance_miles = serializers.FloatField()
    duration_hours = serializers.FloatField()
    provider = serializers.ChoiceField(["valhalla", "osrm"])
    profile = serializers.ChoiceField(["truck", "car"])


class FuelStopOut(serializers.Serializer[Any]):
    sequence = serializers.IntegerField()
    opis_id = serializers.IntegerField()
    name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    location_precision = serializers.ChoiceField(["exit", "place", "cousub", "gnis"])
    location_uncertainty_miles = serializers.FloatField()
    price_per_gallon = serializers.FloatField()
    route_mile = serializers.FloatField()
    off_route_miles = serializers.FloatField()
    gallons = serializers.FloatField()
    cost_usd = serializers.FloatField()


class TotalsOut(serializers.Serializer[Any]):
    distance_miles = serializers.FloatField()
    gallons_used = serializers.FloatField()
    gallons_purchased = serializers.FloatField()
    fuel_cost_usd = serializers.FloatField()
    stops = serializers.IntegerField()
    candidate_stops = serializers.IntegerField()


class MetaOut(serializers.Serializer[Any]):
    external_calls = serializers.DictField(child=serializers.IntegerField())
    cache = serializers.DictField(child=serializers.CharField())
    timings_ms = serializers.DictField(child=serializers.FloatField())
    outside_services_ms = serializers.FloatField()
    our_side_ms = serializers.FloatField()


class RoutePlanResponseSerializer(serializers.Serializer[Any]):
    plan_id = serializers.CharField()
    map_url = serializers.URLField()
    query = serializers.CharField(
        help_text="The request as query parameters: GET it, or add it to a link, to rebuild."
    )
    start = LocationOut
    finish = LocationOut
    route = RouteOut()
    fuel_stops = FuelStopOut(many=True)
    totals = TotalsOut()
    assumptions = serializers.DictField()
    geojson = serializers.JSONField(help_text="GeoJSON FeatureCollection: route and points.")
    attribution = serializers.ListField(child=serializers.CharField())
    meta = MetaOut()


class ErrorDetailOut(serializers.Serializer[Any]):
    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.DictField(required=False)


class ErrorOut(serializers.Serializer[Any]):
    error = ErrorDetailOut()
