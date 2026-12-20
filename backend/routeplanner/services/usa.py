"""Is a point inside the USA? Even-odd test against the Census outline (all states, DC, PR
and island areas as the file has them), loaded once from data/us_boundary.json."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from django.conf import settings

from routeplanner.services.geo import FloatArray


@dataclass(frozen=True, slots=True)
class Ring:
    lon: FloatArray
    lat: FloatArray
    bbox: tuple[float, float, float, float]  # min lon, min lat, max lon, max lat


def load_rings(path: Path) -> tuple[Ring, ...]:
    raw: list[list[list[float]]] = json.loads(path.read_text(encoding="utf-8"))
    rings = []
    for ring in raw:
        arr = np.asarray(ring, dtype=np.float64)
        lon, lat = arr[:, 0], arr[:, 1]
        rings.append(Ring(lon, lat, (lon.min(), lat.min(), lon.max(), lat.max())))
    return tuple(rings)


def point_in_rings(rings: tuple[Ring, ...], lat: float, lon: float) -> bool:
    inside = False
    for ring in rings:
        min_lon, min_lat, max_lon, max_lat = ring.bbox
        if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
            continue
        x0, y0 = ring.lon, ring.lat
        x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
        crosses = (y0 > lat) != (y1 > lat)
        with np.errstate(divide="ignore", invalid="ignore"):
            x_at = x0 + (lat - y0) * (x1 - x0) / (y1 - y0)
        if int(np.count_nonzero(crosses & (lon < x_at))) % 2:
            inside = not inside
    return inside


@cache
def _rings() -> tuple[Ring, ...]:
    return load_rings(settings.US_BOUNDARY_FILE)


def in_usa(lat: float, lon: float) -> bool:
    return point_in_rings(_rings(), lat, lon)
