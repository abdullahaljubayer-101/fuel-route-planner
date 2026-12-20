"""Turn a start or finish into coordinates, with as few outside calls as possible.

Order: coordinates as given (no call), then a local "City, ST" table built from the Census
Gazetteer (no call), then Nominatim (one call, cached, at most one per second for the whole
machine, as its usage policy asks). GEOCODER=none switches Nominatim off.
"""

import csv
import hashlib
import re
from dataclasses import asdict, dataclass
from functools import cache
from typing import Literal

from django.conf import settings
from django.core.cache import cache as django_cache

from routeplanner.naming import name_keys, normalise, without_leading_title
from routeplanner.services import outbound
from routeplanner.services.usa import in_usa
from routeplanner.us_states import STATE_BY_NAME, US_STATES

Source = Literal["coordinates", "local", "nominatim"]
GEOCODE_CACHE_SECONDS = 30 * 24 * 3600
NOT_FOUND_CACHE_SECONDS = 24 * 3600
NOMINATIM_THROTTLE = outbound.Throttle("nominatim", interval=1.0)

_COORDS_RE = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
_URBAN_PREFIX_RE = re.compile(r"^URBAN ")
_COUNTRY_SUFFIX_RE = re.compile(r",?\s*(?:USA|U\.S\.A\.|US|U\.S\.|UNITED STATES)\s*$", re.I)


class LocationError(Exception):
    def __init__(self, query: str, message: str) -> None:
        self.query = query
        super().__init__(message)


class LocationNotFoundError(LocationError):
    pass


class OutsideUSAError(LocationError):
    pass


@dataclass(frozen=True, slots=True)
class GeoPoint:
    query: str
    label: str
    lat: float
    lon: float
    source: Source


def parse_coordinates(text: str) -> tuple[float, float] | None:
    """'36.15,-95.99' -> (36.15, -95.99). Latitude first, as most map apps copy it."""
    match = _COORDS_RE.match(text)
    if not match:
        return None
    lat, lon = float(match.group(1)), float(match.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


@cache
def _local_places() -> dict[tuple[str, str], tuple[str, float, float]]:
    """(name, state) -> (label, lat, lon). Besides each place's own name, weaker aliases are
    added when no other place in the state has that name: 'Town of Pecos' answers 'Pecos',
    'Nashville-Davidson' answers 'Nashville', 'Urban Honolulu' answers 'Honolulu'."""
    table = {}
    aliases = []
    with settings.PLACES_FILE.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            main, others = name_keys(row["name"])
            value = (f"{row['name']}, {row['state']}", float(row["lat"]), float(row["lon"]))
            table[(main, row["state"])] = value
            others.add(without_leading_title(main))
            others.add(_URBAN_PREFIX_RE.sub("", main))
            aliases += [((alias, row["state"]), value) for alias in others if alias != main]
    for key_state, value in aliases:
        table.setdefault(key_state, value)
    return table


def local_lookup(text: str) -> GeoPoint | None:
    """'Tulsa, OK' or 'Tulsa, Oklahoma' from the Census places table."""
    cleaned = _COUNTRY_SUFFIX_RE.sub("", text.strip())
    if "," not in cleaned:
        return None
    city, state_text = (part.strip() for part in cleaned.rsplit(",", 1))
    state = state_text.upper() if state_text.upper() in US_STATES else None
    state = state or STATE_BY_NAME.get(state_text.upper())
    if state is None or not city:
        return None
    found = _local_places().get((normalise(city), state))
    if found is None:
        return None
    label, lat, lon = found
    return GeoPoint(text, label, lat, lon, "local")


def _nominatim(text: str) -> GeoPoint:
    key = "geocode:v2:" + hashlib.sha256(normalise(text).encode()).hexdigest()
    meta = outbound.current_meta()
    cached = django_cache.get(key)
    if cached is not None:
        meta.cache["geocode"] = "hit"
        if cached == "not-found":
            raise LocationNotFoundError(text, f"Could not find '{text}'.")
        found = dict(cached)
        country = found.pop("country")
        point = GeoPoint(**{**found, "query": text})
    else:
        meta.cache["geocode"] = "miss"
        # No countrycodes filter: with it, "Toronto, Canada" comes back as a street in North
        # Dakota. Search everywhere and reject results outside the US instead.
        status, data = outbound.call_json(
            "nominatim",
            "GET",
            f"{settings.NOMINATIM_URL}/search",
            params={"q": text, "format": "jsonv2", "limit": 1, "addressdetails": 1},
            throttle=NOMINATIM_THROTTLE,
        )
        if status != 200 or not isinstance(data, list):
            raise outbound.UpstreamError("nominatim", f"HTTP {status}")
        if not data:
            django_cache.set(key, "not-found", NOT_FOUND_CACHE_SECONDS)
            raise LocationNotFoundError(text, f"Could not find '{text}'.")
        hit = data[0]
        country = str(hit.get("address", {}).get("country_code", "")).lower()
        point = GeoPoint(
            text, str(hit["display_name"]), float(hit["lat"]), float(hit["lon"]), "nominatim"
        )
        # Places outside the US are cached too, so asking again costs no call.
        django_cache.set(key, {**asdict(point), "country": country}, GEOCODE_CACHE_SECONDS)
    if country != "us":
        raise OutsideUSAError(text, f"'{text}' is outside the USA ({point.label}).")
    return point


def geocode(text: str) -> GeoPoint:
    """Coordinates, a local 'City, ST', or Nominatim. Raises LocationError or UpstreamError."""
    text = text.strip()
    coords = parse_coordinates(text)
    if coords is not None:
        point = GeoPoint(text, f"{coords[0]:.5f}, {coords[1]:.5f}", *coords, "coordinates")
    else:
        local = local_lookup(text)
        if local is not None:
            point = local
        elif settings.GEOCODER == "nominatim":
            point = _nominatim(text)
        else:
            raise LocationNotFoundError(
                text,
                f"Could not find '{text}'. The online geocoder is off: use 'City, ST' or "
                "'latitude,longitude'.",
            )
    if not in_usa(point.lat, point.lon):
        raise OutsideUSAError(text, f"'{text}' is outside the USA.")
    return point
