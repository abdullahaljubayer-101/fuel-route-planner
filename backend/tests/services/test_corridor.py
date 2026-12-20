import time
from pathlib import Path

import numpy as np
import pytest

from routeplanner.services.corridor import stops_along_route
from routeplanner.services.geo import segment_miles
from routeplanner.services.stops import load_catalog

HEADER = "opis_id,name,address,city,state,price,lat,lon,precision,uncertainty_miles\n"


def write_catalog(path: Path, rows: list[tuple[int, float, float, str, float]]) -> Path:
    lines = [
        f"{i},Stop {i},Addr,Town,OK,{3 + i / 100:.3f},{lat},{lon},{prec},{unc}\n"
        for i, lat, lon, prec, unc in rows
    ]
    path.write_text(HEADER + "".join(lines), encoding="utf-8")
    return path


def test_finds_stops_with_mile_and_offset(tmp_path: Path) -> None:
    # A straight east-west route along latitude 35 from lon -100 to -99 (about 56.6 miles).
    route = np.array([[35.0, -100.0], [35.0, -99.0]])
    one_mile_lat = 1 / 69.09
    catalog = load_catalog(
        write_catalog(
            tmp_path / "s.csv",
            [
                (1, 35.0 + one_mile_lat, -99.5, "exit", 0.5),  # 1 mile north, mid route
                (2, 35.0 + 3 * one_mile_lat, -99.8, "place", 0.5),  # 3 miles off: too far
                (3, 35.0 + 3 * one_mile_lat, -99.2, "place", 1.5),  # 3 off, 1.5 unsure: in
                (4, 35.0, -99.9, "state", 0.5),  # on the route but too rough to plan with
                (5, 35.0, -99.1, "gnis", 10.0),  # above the uncertainty cap
                (6, 40.0, -99.5, "exit", 0.5),  # far away
            ],
        )
    )
    length = float(segment_miles(route).sum())
    found = stops_along_route(route, length, catalog, max_offroute_miles=2, max_uncertainty_miles=5)
    assert [rs.stop.opis_id for rs in found] == [1, 3]
    assert found[0].off_route_miles == pytest.approx(1.0, abs=0.01)
    assert found[0].route_mile == pytest.approx(length / 2, abs=0.05)
    assert found[1].off_route_miles == pytest.approx(3.0, abs=0.02)


def test_route_miles_are_scaled_to_router_distance(tmp_path: Path) -> None:
    route = np.array([[35.0, -100.0], [35.0, -99.0]])
    catalog = load_catalog(write_catalog(tmp_path / "s.csv", [(1, 35.0, -99.5, "exit", 0.5)]))
    length = float(segment_miles(route).sum())
    found = stops_along_route(route, length * 1.1, catalog, 2, 5)
    assert found[0].route_mile == pytest.approx(length * 1.1 / 2, abs=0.05)


def test_empty_inputs(tmp_path: Path) -> None:
    catalog = load_catalog(write_catalog(tmp_path / "s.csv", [(1, 40.0, -99.5, "state", 0.5)]))
    route = np.array([[35.0, -100.0], [35.0, -99.0]])
    assert stops_along_route(route[:1], 0, catalog, 2, 5) == []
    assert stops_along_route(route, 56, catalog, 2, 5) == []  # nothing plannable
    far = load_catalog(write_catalog(tmp_path / "f.csv", [(1, 45.0, -80.0, "exit", 0.5)]))
    assert stops_along_route(route, 56, far, 2, 5) == []


def test_coast_to_coast_is_fast(tmp_path: Path) -> None:
    """A 2,800-mile route with 40,000 points against 7,000 stops."""
    rng = np.random.default_rng(7)
    lon = np.linspace(-118.2, -74.0, 40_000)
    lat = 34 + 6 * np.sin(np.linspace(0, np.pi, lon.size)) + rng.normal(0, 0.002, lon.size)
    route = np.column_stack((lat, lon))
    stops = rng.uniform([25, -124], [49, -67], (7_000, 2))
    rows = [(i, float(a), float(b), "place", 1.0) for i, (a, b) in enumerate(stops)]
    catalog = load_catalog(write_catalog(tmp_path / "s.csv", rows))
    stops_along_route(route, 2800, catalog, 2, 5)  # warm-up
    start = time.perf_counter()
    found = stops_along_route(route, 2800, catalog, 2, 5)
    elapsed = time.perf_counter() - start
    assert found
    assert elapsed < 0.5  # generous for slow CI machines; typical numbers go in the README
