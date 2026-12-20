"""Small, fast geometry helpers on the sphere (NumPy, no projection needed)."""

import math

import numpy as np
import numpy.typing as npt

EARTH_RADIUS_MILES = 3958.7613

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]
IntArray = npt.NDArray[np.int64]


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def unit_vectors(lat_deg: FloatArray, lon_deg: FloatArray) -> FloatArray:
    """Latitude/longitude to 3D points on the unit sphere, shape (n, 3)."""
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    cos_lat = np.cos(lat)
    return np.column_stack((cos_lat * np.cos(lon), cos_lat * np.sin(lon), np.sin(lat)))


def miles_to_chord(miles: float) -> float:
    """Straight-line distance through the unit sphere that matches a surface distance."""
    return 2.0 * math.sin(min(miles / EARTH_RADIUS_MILES, math.pi) / 2.0)


def chord_to_miles(chord: FloatArray) -> FloatArray:
    return 2.0 * EARTH_RADIUS_MILES * np.arcsin(np.clip(chord / 2.0, 0.0, 1.0))


def decode_polyline(encoded: str, precision: int = 6) -> FloatArray:
    """Decode a Google-style encoded polyline into an (n, 2) array of (lat, lon).

    Vectorised with NumPy: a coast-to-coast route (tens of thousands of points) decodes in a
    few milliseconds, where a pure-Python loop takes tens.
    """
    if not encoded:
        return np.empty((0, 2), dtype=np.float64)
    chunks = np.frombuffer(encoded.encode("ascii"), dtype=np.uint8).astype(np.int64) - 63
    is_last = (chunks & 0x20) == 0
    if not is_last[-1]:
        raise ValueError("Truncated polyline")
    value_id = np.concatenate(([0], np.cumsum(is_last)[:-1]))
    starts = np.flatnonzero(np.concatenate(([True], is_last[:-1])))
    position = np.arange(chunks.size) - starts[value_id]
    values = np.add.reduceat((chunks & 0x1F) << (5 * position), starts)
    deltas = np.where(values & 1, ~(values >> 1), values >> 1)
    if deltas.size % 2:
        raise ValueError("Polyline has an odd number of values")
    return np.cumsum(deltas.reshape(-1, 2), axis=0) / 10.0**precision


def segment_miles(points: FloatArray) -> FloatArray:
    """Great-circle length of each segment of an (n, 2) lat/lon path, shape (n - 1,)."""
    lat, lon = np.radians(points[:, 0]), np.radians(points[:, 1])
    dlat, dlon = np.diff(lat), np.diff(lon)
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:-1]) * np.cos(lat[1:]) * np.sin(dlon / 2) ** 2
    result: FloatArray = 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    return result


def densify(points: FloatArray, max_step_miles: float) -> FloatArray:
    """Add points along long segments so no step is longer than max_step_miles."""
    if len(points) < 2:
        return points
    steps = np.maximum(1, np.ceil(segment_miles(points) / max_step_miles).astype(np.int64))
    if int(steps.max()) == 1:
        return points
    starts = np.repeat(points[:-1], steps, axis=0)
    ends = np.repeat(points[1:], steps, axis=0)
    offsets = np.arange(int(steps.sum())) - np.repeat(np.cumsum(steps) - steps, steps)
    fraction = (offsets / np.repeat(steps, steps))[:, None]
    # Linear in lat/lon: steps are at most a few miles, where this is accurate to metres.
    return np.vstack((starts + (ends - starts) * fraction, points[-1:]))


def simplify(points: FloatArray, tolerance_miles: float) -> FloatArray:
    """Douglas-Peucker simplification, used to keep the response small.

    Gives the same result as the usual recursive version, but splits every open stretch at
    once per round, so a 34,000-point coast-to-coast route needs about 20 NumPy rounds
    instead of thousands of Python steps.
    """
    n = len(points)
    if n < 3:
        return points
    # Work in a local flat projection (miles), good enough for choosing which points to keep.
    lat0 = np.radians(points[:, 0].mean())
    xy = (
        np.column_stack((np.radians(points[:, 1]) * np.cos(lat0), np.radians(points[:, 0])))
        * EARTH_RADIUS_MILES
    )
    keep = np.zeros(n, dtype=bool)
    keep[[0, -1]] = True
    candidates = np.arange(1, n - 1)  # points in stretches that may still need a split
    while candidates.size:
        kept = np.flatnonzero(keep)
        # Each point lies in the stretch between the kept points on either side of it.
        stretch = np.searchsorted(kept, candidates, side="right") - 1
        a, b = xy[kept[stretch]], xy[kept[stretch + 1]]
        seg = b - a
        length2 = np.einsum("ij,ij->i", seg, seg)
        t = np.where(
            length2 > 0,
            np.einsum("ij,ij->i", xy[candidates] - a, seg) / np.where(length2 > 0, length2, 1.0),
            0.0,
        )
        nearest = a + np.clip(t, 0.0, 1.0)[:, None] * seg
        dist = np.hypot(*(xy[candidates] - nearest).T)
        # The farthest point of each stretch (the first one on a tie), if it is too far.
        is_start = np.concatenate(([True], stretch[1:] != stretch[:-1]))
        starts = np.flatnonzero(is_start)
        group = np.cumsum(is_start) - 1
        worst = np.maximum.reduceat(dist, starts)
        split = (dist > tolerance_miles) & (dist == worst[group])
        split_groups, first = np.unique(group[split], return_index=True)
        if split_groups.size == 0:
            break
        keep[candidates[np.flatnonzero(split)[first]]] = True
        # Only the stretches that were just split can need another split.
        reopened = np.zeros(starts.size, dtype=bool)
        reopened[split_groups] = True
        candidates = candidates[reopened[group] & ~keep[candidates]]
    result: FloatArray = points[keep]
    return result
