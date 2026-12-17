"""Small, fast geometry helpers on the sphere (NumPy, no projection needed)."""

import math

import numpy as np
import numpy.typing as npt

EARTH_RADIUS_MILES = 3958.7613

FloatArray = npt.NDArray[np.float64]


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
