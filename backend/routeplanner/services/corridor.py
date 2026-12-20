"""Fuel stops near a route: each stop's mile along the route and its distance off it."""

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from routeplanner.services.geo import (
    FloatArray,
    chord_to_miles,
    densify,
    miles_to_chord,
    segment_miles,
    unit_vectors,
)
from routeplanner.services.stops import Stop, StopCatalog

# The route is resampled so no step is longer than this before the nearest-point search,
# which keeps the search exact enough even where the router returns long straight segments.
DENSIFY_STEP_MILES = 0.5


@dataclass(frozen=True, slots=True)
class RouteStop:
    stop: Stop
    route_mile: float
    off_route_miles: float


def stops_along_route(
    points: FloatArray,
    route_miles: float,
    catalog: StopCatalog,
    max_offroute_miles: float,
    max_uncertainty_miles: float,
) -> list[RouteStop]:
    """Stops whose location, allowing for its uncertainty, is within max_offroute_miles.

    A stop counts if (distance off the route - its location uncertainty) <= max_offroute_miles.
    Stops whose uncertainty is above max_uncertainty_miles are not used. Route miles are scaled
    so the last point is at `route_miles`, the router's own distance. Sorted by route mile.
    """
    if len(points) < 2 or len(catalog) == 0:
        return []
    dense = densify(points, DENSIFY_STEP_MILES)
    seg_len = segment_miles(dense)
    geometry_miles = float(seg_len.sum())
    scale = route_miles / geometry_miles if geometry_miles > 0 else 1.0
    cumulative = np.concatenate(([0.0], np.cumsum(seg_len)))
    route_vectors = unit_vectors(dense[:, 0], dense[:, 1])

    usable = catalog.plannable & (catalog.uncertainty <= max_uncertainty_miles)
    candidates = np.flatnonzero(usable)
    if candidates.size == 0:
        return []
    reach = max_offroute_miles + float(catalog.uncertainty[candidates].max()) + DENSIFY_STEP_MILES
    tree = cKDTree(route_vectors)
    chord, nearest = tree.query(
        catalog.vectors[candidates], distance_upper_bound=miles_to_chord(reach)
    )
    found = np.isfinite(chord)
    candidates, nearest = candidates[found], nearest[found]
    if candidates.size == 0:
        return []

    # Refine: project each stop on the segment before and after its nearest route point.
    points_3d = catalog.vectors[candidates]
    best_dist = np.full(candidates.size, np.inf)
    best_mile = np.zeros(candidates.size)
    last = len(dense) - 1
    for start in (np.maximum(nearest - 1, 0), np.minimum(nearest, last - 1)):
        a, b = route_vectors[start], route_vectors[start + 1]
        ab = b - a
        length2 = np.einsum("ij,ij->i", ab, ab)
        t = np.where(
            length2 > 0,
            np.einsum("ij,ij->i", points_3d - a, ab) / np.where(length2 > 0, length2, 1.0),
            0.0,
        )
        t = np.clip(t, 0.0, 1.0)
        closest = a + t[:, None] * ab
        dist = chord_to_miles(np.linalg.norm(points_3d - closest, axis=1))
        mile = cumulative[start] + t * seg_len[start]
        better = dist < best_dist
        best_dist[better], best_mile[better] = dist[better], mile[better]

    keep = best_dist - catalog.uncertainty[candidates] <= max_offroute_miles
    result = [
        RouteStop(
            stop=catalog.stops[int(i)],
            route_mile=round(float(m) * scale, 3),
            off_route_miles=round(float(d), 3),
        )
        for i, m, d in zip(candidates[keep], best_mile[keep], best_dist[keep], strict=True)
    ]
    result.sort(key=lambda rs: (rs.route_mile, rs.stop.price))
    return result
