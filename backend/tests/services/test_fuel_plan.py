"""The fuel plan against a brute-force solver that shares no code with it.

The brute force tries every set of stops and, for each, solves the purchase amounts as a
linear programme with scipy. Its optimum is the true cheapest plan by definition.
"""

import itertools
import math
import random

import numpy as np
import pytest
from scipy.optimize import linprog

from routeplanner.services.fuel_plan import (
    NoFeasiblePlan,
    Plan,
    Station,
    plan_greedy,
    plan_with_detours,
)

R = 500.0


def legs(stations: list[Station], route: float, detours: bool) -> list[float]:
    """Driving miles origin -> each chosen stop -> finish."""
    off = [s.off_route_miles if detours else 0.0 for s in stations]
    miles = [s.mile for s in stations]
    if not stations:
        return [route]
    out = [miles[0] + off[0]]
    out += [off[i] + miles[i + 1] - miles[i] + off[i + 1] for i in range(len(stations) - 1)]
    out.append(off[-1] + route - miles[-1])
    return out


def brute_force(
    stations: list[Station],
    route: float,
    start: float,
    end: float,
    detours: bool,
    stop_cost: float = 0.0,
) -> float:
    best = math.inf
    for k in range(len(stations) + 1):
        for chosen in itertools.combinations(range(len(stations)), k):
            sub = [stations[i] for i in chosen]
            leg = legs(sub, route, detours)
            if k == 0:
                if start - leg[0] >= end - 1e-9:
                    best = min(best, 0.0)
                continue
            cum = np.cumsum(leg)
            a_ub, b_ub = [], []
            for i in range(k):  # arrive at stop i with >= 0, leave with <= R
                row = [1.0 if j < i else 0.0 for j in range(k)]
                a_ub.append([-x for x in row])
                b_ub.append(start - cum[i])
                a_ub.append([1.0 if j <= i else 0.0 for j in range(k)])
                b_ub.append(R - start + cum[i])
            a_ub.append([-1.0] * k)  # arrive at the finish with >= end
            b_ub.append(start - cum[-1] - end)
            res = linprog([s.price for s in sub], A_ub=a_ub, b_ub=b_ub, bounds=(0, None))
            if res.status == 0:
                # A chosen stop may buy nothing here; the smaller set is tried too, so the
                # minimum still charges stop_cost only for stops that buy.
                best = min(best, res.fun + stop_cost * k)
    return best


def simulate(
    plan: Plan, stations: list[Station], route: float, start: float, end: float, detours: bool
) -> float:
    """Check the plan is drivable and return its cost."""
    bought = {p.station: p.fuel_miles for p in plan.purchases}
    visited = sorted(bought)
    sub = [stations[i] for i in visited]
    fuel = start
    for i, leg in enumerate(legs(sub, route, detours)):
        fuel -= leg
        assert fuel >= -1e-6, "ran out of fuel"
        if i < len(sub):
            fuel += bought[visited[i]]
            assert fuel <= R + 1e-6, "bought more than the tank holds"
    assert fuel >= end - 1e-6, "finished with too little fuel"
    return sum(bought[i] * stations[i].price for i in visited)


def random_case(
    rng: random.Random,
) -> tuple[list[Station], float, float, float]:
    n = rng.randint(2, 8)
    route = rng.uniform(100, 1800)
    stations = sorted(
        (
            Station(
                mile=round(rng.uniform(0, route), 1),
                price=round(rng.uniform(3, 5), 3),
                off_route_miles=round(rng.choice([0.0, rng.uniform(0, 3), rng.uniform(0, 40)]), 2),
            )
            for _ in range(n)
        ),
        key=lambda s: s.mile,
    )
    start = rng.choice([0.0, R, rng.uniform(0, R)])
    end = rng.choice([0.0, 0.0, rng.uniform(0, R / 2)])
    return stations, route, start, end


@pytest.mark.parametrize("seed", range(100))
@pytest.mark.parametrize("detours", [False, True])
def test_matches_brute_force(seed: int, detours: bool) -> None:
    stations, route, start, end = random_case(random.Random(seed))
    expected = brute_force(stations, route, start, end, detours)
    solver = plan_with_detours if detours else plan_greedy
    if math.isinf(expected):
        with pytest.raises(NoFeasiblePlan):
            solver(stations, route, R, start, end)
        return
    plan = solver(stations, route, R, start, end)
    cost = simulate(plan, stations, route, start, end, detours)
    assert cost == pytest.approx(expected, rel=1e-7, abs=1e-6)
    assert plan.cost_per_mpg == pytest.approx(cost, rel=1e-9, abs=1e-9)


@pytest.mark.parametrize("seed", range(60))
@pytest.mark.parametrize("detours", [False, True])
def test_stop_cost_matches_brute_force(seed: int, detours: bool) -> None:
    rng = random.Random(50_000 + seed)
    stations, route, start, end = random_case(rng)
    if not detours:
        stations = [Station(s.mile, s.price) for s in stations]
    stop_cost = rng.choice([1.0, 50.0, 300.0, 2000.0])
    expected = brute_force(stations, route, start, end, detours, stop_cost)
    if math.isinf(expected):
        with pytest.raises(NoFeasiblePlan):
            plan_with_detours(stations, route, R, start, end, stop_cost)
        return
    plan = plan_with_detours(stations, route, R, start, end, stop_cost)
    cost = simulate(plan, stations, route, start, end, detours)
    assert cost + stop_cost * len(plan.purchases) == pytest.approx(expected, rel=1e-7, abs=1e-6)


def test_stop_cost_trades_fuel_price_for_fewer_stops() -> None:
    # Empty tank, a 450-mile trip, two stops a cent apart. Without a stop cost the plan buys
    # 200 miles at the first and 250 at the cheaper second ($1,347.50 per mpg); a stop cost of
    # 100 makes one stop ($1,350 + 100) beat two ($1,347.50 + 200).
    stations = [Station(0, 3.00), Station(200, 2.99)]
    assert len(plan_with_detours(stations, 450, R, 0).purchases) == 2
    one = plan_with_detours(stations, 450, R, 0, stop_cost=100)
    assert [(p.station, p.fuel_miles) for p in one.purchases] == [(0, 450)]


def test_negative_stop_cost_is_refused() -> None:
    with pytest.raises(ValueError, match="stop_cost"):
        plan_with_detours([], 100, R, R, stop_cost=-1)


@pytest.mark.parametrize("seed", range(300))
def test_greedy_equals_dp_without_detours(seed: int) -> None:
    rng = random.Random(10_000 + seed)
    route = rng.uniform(500, 3000)
    stations = sorted(
        (Station(rng.uniform(0, route), round(rng.uniform(3, 5), 3)) for _ in range(40)),
        key=lambda s: s.mile,
    )
    start = rng.uniform(0, R)
    try:
        greedy = plan_greedy(stations, route, R, start)
    except NoFeasiblePlan:
        with pytest.raises(NoFeasiblePlan):
            plan_with_detours(stations, route, R, start)
        return
    dp = plan_with_detours(stations, route, R, start)
    assert dp.cost_per_mpg == pytest.approx(greedy.cost_per_mpg, rel=1e-9)


def test_short_trip_needs_no_stop() -> None:
    plan = plan_greedy([Station(100, 3.5)], 300, R, start_fuel_miles=R)
    assert plan.purchases == ()
    assert plan.cost_per_mpg == 0


def test_buys_only_what_is_needed_to_finish() -> None:
    plan = plan_greedy([Station(400, 4.0)], 700, R, start_fuel_miles=R)
    assert len(plan.purchases) == 1
    assert plan.purchases[0].station == 0
    assert plan.purchases[0].fuel_miles == pytest.approx(200)


def test_fills_up_at_cheap_stop_before_expensive_stretch() -> None:
    stations = [Station(100, 3.0), Station(550, 5.0)]
    plan = plan_greedy(stations, 1000, R, start_fuel_miles=100)
    bought = {p.station: p.fuel_miles for p in plan.purchases}
    assert bought[0] == pytest.approx(R)
    assert bought[1] == pytest.approx(400)  # arrives with 50, needs 450 more


def test_gap_error_says_where() -> None:
    with pytest.raises(NoFeasiblePlan) as err:
        plan_greedy([Station(300, 3.0), Station(900, 3.0)], 1000, R, start_fuel_miles=R)
    assert (err.value.gap_start_mile, err.value.gap_end_mile) == (300, 900)
    assert "mile 300.0 and mile 900.0" in str(err.value)
    assert err.value.reason == "gap"


def test_gap_at_the_start_with_empty_tank() -> None:
    with pytest.raises(NoFeasiblePlan) as err:
        plan_greedy([Station(10, 3.0)], 100, R, start_fuel_miles=0)
    assert err.value.gap_start_mile == 0
    assert err.value.reason == "start_fuel"


def test_gap_at_the_finish_when_fuel_must_be_left() -> None:
    with pytest.raises(NoFeasiblePlan) as err:
        plan_greedy([Station(200, 3.0)], 300, R, start_fuel_miles=R, end_fuel_miles=R)
    assert (err.value.gap_start_mile, err.value.reason) == (200, "end_fuel")


def test_detours_can_make_a_trip_impossible() -> None:
    # The only stop is 30 miles off the route: 490 + 2 x 30 is more than a tank.
    with pytest.raises(NoFeasiblePlan) as err:
        plan_with_detours([Station(490, 3.0, off_route_miles=30)], 980, R, start_fuel_miles=R)
    assert err.value.reason == "detour"


def test_detour_counts_in_fuel_used() -> None:
    plan = plan_with_detours([Station(300, 3.0, off_route_miles=5)], 600, R, start_fuel_miles=R)
    assert plan.fuel_used_miles == pytest.approx(610)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"range_miles": 0}, "range_miles"),
        ({"start_fuel_miles": 600}, "start and end"),
        ({"end_fuel_miles": -1}, "start and end"),
    ],
)
def test_rejects_bad_inputs(kwargs: dict[str, float], message: str) -> None:
    args: dict[str, float] = {"range_miles": R, "start_fuel_miles": R, "end_fuel_miles": 0}
    args.update(kwargs)
    with pytest.raises(ValueError, match=message):
        plan_greedy([], 100, **args)


def test_rejects_unsorted_stations() -> None:
    with pytest.raises(ValueError, match="sorted"):
        plan_greedy([Station(200, 3), Station(100, 3)], 300, R, R)


def test_rejects_negative_detour() -> None:
    with pytest.raises(ValueError, match="off_route"):
        plan_with_detours([Station(200, 3, off_route_miles=-1)], 300, R, R)
