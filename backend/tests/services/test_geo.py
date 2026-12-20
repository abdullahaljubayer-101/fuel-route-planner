import math

import numpy as np
import pytest

from routeplanner.services.geo import (
    EARTH_RADIUS_MILES,
    chord_to_miles,
    decode_polyline,
    densify,
    haversine_miles,
    miles_to_chord,
    segment_miles,
    simplify,
)


def encode(points: list[tuple[float, float]], precision: int = 6) -> str:
    """Reference encoder, written from the format description, one value at a time."""
    out, prev = [], (0, 0)
    for lat, lon in points:
        cur = (round(lat * 10**precision), round(lon * 10**precision))
        for delta in (cur[0] - prev[0], cur[1] - prev[1]):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        prev = cur
    return "".join(out)


def test_haversine_known_distance() -> None:
    # New York to Los Angeles is about 2,445 miles in a straight line.
    assert haversine_miles(40.7128, -74.0060, 34.0522, -118.2437) == pytest.approx(2445, abs=5)


def test_chord_round_trip() -> None:
    for miles in (0.1, 2.0, 500.0, 3000.0):
        assert float(chord_to_miles(np.array(miles_to_chord(miles)))) == pytest.approx(miles)


def test_decode_matches_reference_encoder() -> None:
    rng = np.random.default_rng(1)
    pts = [(float(a), float(b)) for a, b in rng.uniform([25, -124], [49, -67], (500, 2))]
    decoded = decode_polyline(encode(pts))
    assert decoded == pytest.approx(np.array(pts), abs=1e-6)


def test_decode_precision_5_google_example() -> None:
    # Example from Google's polyline documentation.
    decoded = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
    expected = np.array([[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]])
    assert decoded == pytest.approx(expected)


def test_decode_empty_and_broken() -> None:
    assert decode_polyline("").shape == (0, 2)
    with pytest.raises(ValueError, match="Truncated"):
        decode_polyline("_p~iF~ps|U_")
    with pytest.raises(ValueError, match="odd"):
        decode_polyline("_p~iF")


def test_segment_miles_and_densify() -> None:
    pts = np.array([[35.0, -100.0], [35.0, -99.0], [36.0, -99.0]])
    seg = segment_miles(pts)
    assert seg[1] == pytest.approx(69.09, abs=0.1)  # one degree of latitude
    dense = densify(pts, 0.5)
    assert segment_miles(dense).max() <= 0.5 + 1e-9
    assert segment_miles(dense).sum() == pytest.approx(seg.sum(), rel=1e-4)
    assert (dense[[0, -1]] == pts[[0, -1]]).all()
    assert densify(pts, 1000) is pts
    assert len(densify(pts[:1], 1)) == 1


def test_simplify_keeps_shape_within_tolerance() -> None:
    lon = np.linspace(-100, -90, 2001)
    lat = 35 + 0.5 * np.sin(np.linspace(0, math.pi, lon.size))
    pts = np.column_stack((lat, lon))
    small = simplify(pts, 0.05)
    assert 3 < len(small) < 200
    assert (small[[0, -1]] == pts[[0, -1]]).all()
    assert len(simplify(pts[:2], 1)) == 2
    loop = np.array([[35.0, -100.0], [35.1, -100.0], [35.0, -100.0]])
    assert len(simplify(loop, 0.01)) == 3


def reference_simplify(points: np.ndarray, tolerance: float) -> np.ndarray:
    """Textbook recursive Douglas-Peucker in the same flat projection, for comparison."""
    lat0 = np.radians(points[:, 0].mean())
    xy = np.column_stack((np.radians(points[:, 1]) * np.cos(lat0), np.radians(points[:, 0])))
    xy = xy * EARTH_RADIUS_MILES
    keep = np.zeros(len(points), dtype=bool)
    keep[[0, -1]] = True

    def split(first: int, last: int) -> None:
        if last - first < 2:
            return
        a, b = xy[first], xy[last]
        seg = b - a
        best, best_dist = -1, -1.0
        for i in range(first + 1, last):
            length2 = float(seg @ seg)
            t = 0.0 if length2 == 0 else min(1.0, max(0.0, float((xy[i] - a) @ seg) / length2))
            d = float(np.hypot(*(xy[i] - (a + t * seg))))
            if d > best_dist:
                best, best_dist = i, d
        if best_dist > tolerance:
            keep[best] = True
            split(first, best)
            split(best, last)

    split(0, len(points) - 1)
    return points[keep]


@pytest.mark.parametrize("seed", range(40))
def test_simplify_matches_the_textbook_version(seed: int) -> None:
    rng = np.random.default_rng(seed)
    size = int(rng.integers(3, 300))
    steps = rng.normal(0, 0.01, (size, 2))
    if seed % 4 == 0:  # repeated points and exact ties
        steps[rng.integers(0, size, size // 5)] = 0.0
        steps = steps.round(3)
    pts = np.array([35.0, -100.0]) + np.cumsum(steps, axis=0)
    tolerance = float(rng.choice([0.0, 0.05, 0.2, 1.0]))
    assert np.array_equal(simplify(pts, tolerance), reference_simplify(pts, tolerance))
