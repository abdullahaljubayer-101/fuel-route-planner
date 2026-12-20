"""The cheapest way to buy fuel along a fixed route: pure functions, no Django, no I/O.

Units: distances and fuel are both measured in miles of driving (fuel in "miles of range"),
which keeps the maths free of the mpg factor. Callers convert to gallons at the edge.

Two exact algorithms:

* `plan_greedy` (default, detours not counted): the classic greedy for the gas station
  problem on a line. At each stop, if a cheaper stop is within one tank, buy just enough to
  reach the nearest such stop; otherwise fill the tank and drive to the cheapest stop in
  range. O(n) after an O(n) "next cheaper stop" pass.
* `plan_with_detours` (detours counted): getting to a stop and back costs 2 x its off-route
  miles, so which stops you use changes how much fuel the trip needs and the greedy is no
  longer optimal. This is the exact dynamic programme of Khuller, Malekian and Mestre (2007,
  "To fill or not to fill: the gas station problem"): between two consecutive stops u and v of
  an optimal plan you either fill up at u (when u is not dearer than v) or buy just enough at u
  to reach v. So the fuel on arrival at any stop takes one of a few known values, and a
  backward pass over (stop, arrival fuel) finds the optimum in O(n^2 log n).

Both turn the start and finish into ordinary stops, so there are no special cases:
the fuel already in the tank becomes a free stop R - S miles before the start (fill up there
for $0 and you arrive at mile 0 with S), and fuel required at the finish becomes extra miles
after it (arrive with E left = run dry E miles later).
"""

import bisect
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

EPSILON = 1e-9


@dataclass(frozen=True, slots=True)
class Station:
    mile: float  # position along the route
    price: float  # per gallon
    off_route_miles: float = 0.0  # one way; only used when detours count


@dataclass(frozen=True, slots=True)
class Purchase:
    station: int  # index into the stations passed in
    fuel_miles: float  # amount bought, in miles of range


@dataclass(frozen=True, slots=True)
class Plan:
    purchases: tuple[Purchase, ...]
    cost_per_mpg: float  # sum(price x miles bought); divide by mpg for dollars
    fuel_used_miles: float  # route miles, plus detours when they count


GapReason = Literal["gap", "start_fuel", "end_fuel", "detour"]


class NoFeasiblePlan(Exception):  # noqa: N818 (domain name, reads better at call sites)
    """No plan exists. `reason` says why:

    - "gap": a stretch of the route between two stops is longer than one tank;
    - "start_fuel": the starting fuel does not reach the first usable stop;
    - "end_fuel": the last usable stop is too far from the finish to arrive with the fuel asked;
    - "detour": every gap fits in a tank, but not once the detours to the stops are added.
    """

    def __init__(self, gap_start_mile: float, gap_end_mile: float, reason: GapReason) -> None:
        self.gap_start_mile = gap_start_mile
        self.gap_end_mile = gap_end_mile
        self.reason = reason
        super().__init__(
            f"No fuel stop between mile {gap_start_mile:.1f} and mile {gap_end_mile:.1f}"
        )


def _check_inputs(
    stations: Sequence[Station], route_miles: float, range_miles: float, start: float, end: float
) -> None:
    if range_miles <= 0 or route_miles < 0:
        raise ValueError("range_miles must be positive and route_miles not negative")
    if not (0 <= start <= range_miles and 0 <= end <= range_miles):
        raise ValueError("start and end fuel must be between 0 and range_miles")
    if any(b.mile < a.mile for a, b in pairwise(stations)):
        raise ValueError("stations must be sorted by mile")


def _find_gap(positions: Sequence[float], range_miles: float, route_miles: float) -> None:
    """Positions are [virtual start, stations..., virtual finish], as built by the planners."""
    last = len(positions) - 2
    for i, (a, b) in enumerate(pairwise(positions)):
        if b - a > range_miles + EPSILON:
            reason: GapReason = "gap"
            if i == 0 and a < -EPSILON:
                reason = "start_fuel"
            elif i == last and b > route_miles + EPSILON:
                reason = "end_fuel"
            raise NoFeasiblePlan(max(a, 0.0), min(b, route_miles), reason)


def plan_greedy(
    stations: Sequence[Station],
    route_miles: float,
    range_miles: float,
    start_fuel_miles: float,
    end_fuel_miles: float = 0.0,
) -> Plan:
    """Cheapest plan when only route miles use fuel. `stations` must be sorted by mile."""
    _check_inputs(stations, route_miles, range_miles, start_fuel_miles, end_fuel_miles)
    n = len(stations)
    # Node 0: free virtual stop before the start; nodes 1..n: stations; node n+1: the finish.
    pos = [start_fuel_miles - range_miles, *(s.mile for s in stations)]
    pos.append(route_miles + end_fuel_miles)
    price = [0.0, *(s.price for s in stations), -math.inf]
    _find_gap(pos, range_miles, route_miles)

    next_cheaper = [n + 1] * (n + 2)
    stack: list[int] = []
    for i in range(n + 1, -1, -1):
        while stack and price[stack[-1]] >= price[i]:
            stack.pop()
        if stack:
            next_cheaper[i] = stack[-1]
        stack.append(i)

    purchases: list[Purchase] = []
    cost = 0.0
    node, fuel = 0, 0.0
    while node != n + 1:
        target = next_cheaper[node]
        if pos[target] - pos[node] <= range_miles + EPSILON:
            buy = max(0.0, pos[target] - pos[node] - fuel)
        else:
            buy = range_miles - fuel
            reach = bisect.bisect_right(pos, pos[node] + range_miles + EPSILON) - 1
            target = min(range(node + 1, reach + 1), key=lambda j: (price[j], -j))
        if buy > EPSILON and node != 0:
            purchases.append(Purchase(node - 1, buy))
            cost += buy * price[node]
        fuel += buy - (pos[target] - pos[node])
        node = target
    return Plan(tuple(purchases), cost, route_miles)


def plan_with_detours(
    stations: Sequence[Station],
    route_miles: float,
    range_miles: float,
    start_fuel_miles: float,
    end_fuel_miles: float = 0.0,
    stop_cost: float = 0.0,
) -> Plan:
    """Cheapest plan when reaching a stop costs 2 x its off-route miles. Exact (see module doc).

    `stop_cost` is a fixed cost for every stop where fuel is bought, in the same units as
    price x fuel miles. It still fits the structure above: a cheapest plan with a stop cost is a
    cheapest plan for its own number of stops, and Khuller et al. show that such plans have the
    same "fill up or buy just enough" shape, so the same search finds it.
    """
    _check_inputs(stations, route_miles, range_miles, start_fuel_miles, end_fuel_miles)
    if any(s.off_route_miles < 0 for s in stations):
        raise ValueError("off_route_miles must not be negative")
    if stop_cost < 0:
        raise ValueError("stop_cost must not be negative")
    n, cap = len(stations), range_miles
    pos = [start_fuel_miles - cap, *(s.mile for s in stations), route_miles + end_fuel_miles]
    price = [0.0, *(s.price for s in stations), -math.inf]
    off = [0.0, *(s.off_route_miles for s in stations), 0.0]
    _find_gap(pos, cap, route_miles)

    def dist(u: int, v: int) -> float:
        return off[u] + pos[v] - pos[u] + off[v]

    inf = math.inf
    # cost_empty[v]: cheapest cost from v when arriving with an empty tank.
    # cost_full[v][u]: cheapest cost from v when arriving from u after filling up at u.
    cost_empty = [inf] * (n + 2)
    cost_full: list[dict[int, float]] = [{} for _ in range(n + 2)]
    # Decisions, for rebuilding the plan: (next node, fuel bought here, filled up?)
    choice_empty: list[tuple[int, float] | None] = [None] * (n + 2)
    choice_full: list[dict[int, tuple[int, float]]] = [{} for _ in range(n + 2)]
    cost_empty[n + 1] = 0.0

    for u in range(n, -1, -1):
        last = bisect.bisect_right(pos, pos[u] + cap + EPSILON) - 1
        ahead = [v for v in range(u + 1, last + 1) if dist(u, v) <= cap + EPSILON]
        options = _Options.build(
            u, ahead, price, cap, cost_full, cost_empty, dist, stop_cost if u else 0.0
        )
        c, v, buy = options.best(0.0)
        cost_empty[u], choice_empty[u] = c, ((v, buy) if v >= 0 else None)
        if u == 0:
            break
        for w in range(u - 1, -1, -1):
            if pos[u] - pos[w] > cap + EPSILON:
                break
            d = dist(w, u)
            if price[w] <= price[u] and d <= cap + EPSILON:
                c, v, buy = options.best(cap - d)
                cost_full[u][w] = c
                if v >= 0:
                    choice_full[u][w] = (v, buy)

    if cost_empty[0] == inf:
        # Every gap fits in one tank, but the detours make the plan impossible.
        raise NoFeasiblePlan(0.0, route_miles, "detour")

    purchases: list[Purchase] = []
    node, arrived_from_fill = 0, -1
    used = route_miles
    while node != n + 1:
        step = choice_empty[node] if arrived_from_fill < 0 else choice_full[node][arrived_from_fill]
        assert step is not None
        nxt, buy = step
        if node != 0:
            used += 2 * off[node]
            if buy > EPSILON:
                purchases.append(Purchase(node - 1, buy))
        filled = price[node] <= price[nxt]
        arrived_from_fill = node if filled else -1
        node = nxt
    cost = sum(p.fuel_miles * stations[p.station].price for p in purchases)
    return Plan(tuple(purchases), cost, used)


@dataclass(frozen=True, slots=True)
class _Options:
    """The two ways to leave stop u (Khuller et al., lemma 1), ready to price for any arrival."""

    cap: float
    price: float
    stop_cost: float  # charged when fuel is bought here
    fill_cost: float  # best cost after filling up here (option A), inf if none
    fill_to: int
    neg_dist: list[float]  # option B targets, by distance descending (negated for bisect)
    suffix_best: list[tuple[float, int]]  # best (d x price + cost, stop) among d >= neg_dist[k]
    dist_to: dict[int, float]

    @classmethod
    def build(
        cls,
        u: int,
        ahead: list[int],
        price: list[float],
        cap: float,
        cost_full: list[dict[int, float]],
        cost_empty: list[float],
        dist: Callable[[int, int], float],
        stop_cost: float,
    ) -> "_Options":
        # Option A: fill up at u, then drive to a stop that is not cheaper than u.
        fill_cost, fill_to = math.inf, -1
        for v in ahead:
            if price[u] <= price[v]:
                c = cost_full[v].get(u, math.inf)
                if c < fill_cost:
                    fill_cost, fill_to = c, v
        # Option B: buy just enough at u to reach a cheaper stop v (needs arrival fuel <= d).
        targets = sorted(
            ((dist(u, v), v) for v in ahead if price[u] > price[v] and cost_empty[v] < math.inf),
            reverse=True,
        )
        suffix_best: list[tuple[float, int]] = []
        best: tuple[float, int] = (math.inf, -1)
        for d, v in targets:
            best = min(best, (d * price[u] + cost_empty[v], v))
            suffix_best.append(best)
        return cls(
            cap=cap,
            price=price[u],
            stop_cost=stop_cost,
            fill_cost=fill_cost,
            fill_to=fill_to,
            neg_dist=[-d for d, _ in targets],
            suffix_best=suffix_best,
            dist_to={v: d for d, v in targets},
        )

    def best(self, arrival: float) -> tuple[float, int, float]:
        """(cost, next stop, fuel bought here) when arriving with `arrival` miles of fuel."""
        options: list[tuple[float, int, float]] = []
        if self.fill_to >= 0:
            buy = self.cap - arrival
            options.append((buy * self.price + self.fill_cost, self.fill_to, buy))
        k = bisect.bisect_right(self.neg_dist, -arrival + EPSILON) - 1  # last target with d >= g
        if k >= 0:
            value, v = self.suffix_best[k]
            options.append((value - arrival * self.price, v, self.dist_to[v] - arrival))
        return min(
            ((c + (self.stop_cost if buy > EPSILON else 0.0), v, buy) for c, v, buy in options),
            default=(math.inf, -1, 0.0),
        )
