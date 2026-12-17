"""The whole trip, with the router and the stop file replaced by small known ones.

The route runs due north along longitude -100 from latitude 30 (Texas) to about 44.5 (South
Dakota). Along a meridian, distance is proportional to latitude, so a stop's route mile is
easy to place by hand and the expected plan can be worked out on paper.
"""

import io
import json
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from routeplanner.services import outbound, planner
from routeplanner.services.geo import haversine_miles
from routeplanner.services.planner import FuelGapError, PlanOptions, SamePlaceError, plan_trip
from routeplanner.services.routing import Route
from routeplanner.services.stops import load_catalog
from tests.services.test_geo import encode

HEADER = "opis_id,name,address,city,state,price,lat,lon,precision,uncertainty_miles\n"
START_LAT, LON = 30.0, -100.0
MILES_PER_DEGREE = haversine_miles(0.0, LON, 1.0, LON)


def lat_at(mile: float) -> float:
    return START_LAT + mile / MILES_PER_DEGREE


@pytest.fixture
def trip(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):  # type: ignore[no-untyped-def]
    """Returns a function that sets up a trip of `miles` with stops given as
    (mile, price, uncertainty) or (mile, price, uncertainty, miles east of the route)."""

    def setup(miles: float, stops: list[tuple[float, ...]]) -> str:
        rows = []
        for i, (mile, price, unc, *east) in enumerate(stops, start=1):
            lat = lat_at(mile)
            lon = LON + (east[0] if east else 0.0) / haversine_miles(lat, 0.0, lat, 1.0)
            rows.append(f"{i},Stop {i},Addr {i},Town,TX,{price},{lat:.6f},{lon:.6f},place,{unc}\n")
        path = tmp_path / "stops.csv"
        path.write_text(HEADER + "".join(rows), encoding="utf-8")
        catalog = load_catalog(path)
        end_lat = lat_at(miles)
        line = encode([(lat_at(m), LON) for m in range(0, int(miles) + 1, 50)] + [(end_lat, LON)])
        route = Route("valhalla", "truck", miles, miles / 55, line)
        monkeypatch.setattr(planner, "get_catalog", lambda: catalog)
        monkeypatch.setattr(planner, "get_route", lambda start, finish: route)
        return f"{end_lat:.6f},{LON}"

    return setup


def run(finish: str, **options: object) -> planner.TripPlan:
    with outbound.tracking():
        return plan_trip(f"{START_LAT},{LON}", finish, PlanOptions(**options))  # type: ignore[arg-type]


def test_short_trip_needs_no_stop(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(300, [(100, 3.0, 0.5)])
    result = run(finish)
    assert result.fuel_stops == []
    assert result.gallons_used == pytest.approx(30)
    assert result.gallons_purchased == 0
    assert result.fuel_cost_usd == 0
    assert result.candidates == 1


def test_long_trip_buys_at_the_cheap_stop_then_only_what_it_needs(trip) -> None:  # type: ignore[no-untyped-def]
    # Full tank (500 mi). Drive to the $3 stop at 450, fill up (450 mi of fuel), drive to the
    # $5 stop at 700 with 250 left and buy just the 50 mi still needed. The $4 stop is skipped.
    finish = trip(1000, [(300, 4.0, 0.5), (450, 3.0, 0.5), (700, 5.0, 0.5)])
    result = run(finish)
    assert [s.route_stop.stop.opis_id for s in result.fuel_stops] == [2, 3]
    assert [s.sequence for s in result.fuel_stops] == [1, 2]
    assert [s.gallons for s in result.fuel_stops] == pytest.approx([45, 5], abs=0.01)
    assert result.fuel_cost_usd == pytest.approx(45 * 3 + 5 * 5, abs=0.05)
    assert result.gallons_used == pytest.approx(100)
    assert result.gallons_purchased == pytest.approx(50, abs=0.01)
    assert result.assumptions["start_fuel_gallons"] == 50


def test_empty_start_and_full_finish_change_what_is_bought(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(300, [(0, 3.0, 0.5), (200, 2.0, 0.5), (250, 9.0, 0.5)])
    result = run(finish, start_fuel_fraction=0.0, end_fuel_fraction=0.5)
    # 200 mi at $3 to reach the $2 stop, then 100 to drive + 250 to keep, all at $2.
    assert [s.gallons for s in result.fuel_stops] == pytest.approx([20, 35], abs=0.01)
    assert result.gallons_purchased == pytest.approx(55, abs=0.01)


def test_stop_cost_avoids_stopping_for_a_cent(trip) -> None:  # type: ignore[no-untyped-def]
    # Nearly empty start, 450 miles, two stops a cent apart (see the fuel_plan test).
    finish = trip(450, [(0, 3.00, 0.5), (200, 2.99, 0.5)])
    cheapest = run(finish, start_fuel_fraction=0.0, stop_cost_usd=0.0)
    assert len(cheapest.fuel_stops) == 2
    assert cheapest.fuel_cost_usd == pytest.approx(134.75)
    one_stop = run(finish, start_fuel_fraction=0.0, stop_cost_usd=10.0)
    assert [s.gallons for s in one_stop.fuel_stops] == pytest.approx([45], abs=0.01)
    assert one_stop.fuel_cost_usd == pytest.approx(135.0)  # fuel only; the stop cost is not money
    assert one_stop.assumptions["stop_cost_usd"] == 10.0


def test_start_fuel_too_low_is_explained(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(600, [(100, 3.0, 0.5)])
    with pytest.raises(FuelGapError) as err:
        run(finish, start_fuel_fraction=0.1)
    assert err.value.reason == "start_fuel"
    assert "lasts 50 miles" in str(err.value)
    assert "mile 100" in str(err.value)


def test_end_fuel_too_high_is_explained(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(300, [(200, 3.0, 0.5)])
    with pytest.raises(FuelGapError) as err:
        run(finish, end_fuel_fraction=1.0)
    assert err.value.reason == "end_fuel"
    assert "mile 200" in str(err.value)
    assert "500 miles of fuel left" in str(err.value)


def test_gap_error_says_where(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(1200, [(300, 3.0, 0.5)])
    with pytest.raises(FuelGapError) as err:
        run(finish)
    assert err.value.start_mile == pytest.approx(300, abs=0.1)
    assert err.value.end_mile == pytest.approx(1200, abs=0.1)
    assert err.value.near[0] == pytest.approx(lat_at(300), abs=0.01)
    assert err.value.reason == "gap"
    assert "mile 300" in str(err.value)


def test_rough_stops_are_left_out(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(800, [(400, 1.0, 40.0), (450, 3.0, 0.5)])
    result = run(finish)
    assert [s.route_stop.stop.opis_id for s in result.fuel_stops] == [2]


def test_counting_detours_uses_the_extra_fuel(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(700, [(400, 3.0, 0.5, 1.5)])
    plain = run(finish)
    detour = run(finish, count_detour=True, max_offroute_miles=2.0)
    # Detour counted: 2 x 1.5 miles more fuel used, bought at the one stop.
    assert detour.assumptions["count_detour"] is True
    assert detour.gallons_used == pytest.approx(plain.gallons_used + 0.3, abs=0.01)
    assert detour.fuel_cost_usd == pytest.approx(plain.fuel_cost_usd + 0.3 * 3.0, abs=0.02)


def test_detours_that_break_the_trip_are_explained(trip) -> None:  # type: ignore[no-untyped-def]
    # The only stop is 6 miles off the route at mile 495: 495 + 6 is more than a tank.
    finish = trip(990, [(495, 3.0, 0.5, 6.0)])
    assert run(finish, max_offroute_miles=8.0).fuel_stops  # fine when detours are not counted
    with pytest.raises(FuelGapError) as err:
        run(finish, count_detour=True, max_offroute_miles=8.0)
    assert err.value.reason == "detour"


def test_same_place_is_refused(trip) -> None:  # type: ignore[no-untyped-def]
    trip(300, [])
    with pytest.raises(SamePlaceError):
        run(f"{START_LAT + 0.0005},{LON}")


def test_every_stage_is_timed(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(300, [])
    with outbound.tracking() as meta:
        plan_trip(f"{START_LAT},{LON}", finish, PlanOptions())
    assert set(meta.timings_ms) >= {
        "geocode_ms",
        "route_ms",
        "decode_ms",
        "stops_near_route_ms",
        "fuel_plan_ms",
    }


def test_plan_trip_command_prints_text_and_json(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(1000, [(300, 4.0, 0.5), (450, 3.0, 0.5), (700, 5.0, 0.5)])
    out = io.StringIO()
    call_command("plan_trip", f"{START_LAT},{LON}", finish, stdout=out)
    assert "Fuel used 100.0 gal, bought 50.0 gal" in out.getvalue()
    out = io.StringIO()
    call_command("plan_trip", f"{START_LAT},{LON}", finish, "--json", stdout=out)
    data = json.loads(out.getvalue())
    assert [s["opis_id"] for s in data["fuel_stops"]] == [2, 3]
    assert data["provider"] == "valhalla/truck"


def test_plan_trip_command_reports_errors(trip) -> None:  # type: ignore[no-untyped-def]
    finish = trip(1200, [(300, 3.0, 0.5)])
    with pytest.raises(CommandError, match="mile 300"):
        call_command("plan_trip", f"{START_LAT},{LON}", finish)
