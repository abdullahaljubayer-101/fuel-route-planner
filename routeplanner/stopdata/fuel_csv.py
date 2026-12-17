"""Read and clean the fuel price list supplied with the assessment."""

import csv
import statistics
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from routeplanner.stopdata.us_states import US_STATES

DuplicateRule = Literal["median", "mean", "min", "max", "first", "last"]

MIN_VALID_PRICE = 0.5
MAX_VALID_PRICE = 15.0

_PRICE_RULES: dict[DuplicateRule, Callable[[list[float]], float]] = {
    "median": statistics.median,
    "mean": statistics.fmean,
    "min": min,
    "max": max,
    "first": lambda prices: prices[0],
    "last": lambda prices: prices[-1],
}


@dataclass(frozen=True, slots=True)
class Station:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    rack_id: int
    price: float
    source_rows: int


@dataclass(slots=True)
class CleaningReport:
    rows_read: int = 0
    rows_with_stray_spaces: int = 0
    dropped_non_us: Counter[str] = field(default_factory=Counter)
    dropped_bad_price: int = 0
    dropped_bad_id: int = 0
    duplicate_ids: int = 0
    duplicate_ids_with_different_prices: int = 0
    duplicate_ids_with_different_names: int = 0
    exact_duplicate_rows: int = 0
    stations: int = 0


def _clean(value: str) -> str:
    return " ".join(value.split())


def _pick_text(values: list[str]) -> str:
    """Most common spelling; ties go to the longest (most descriptive) one."""
    counts = Counter(values)
    return max(counts, key=lambda v: (counts[v], len(v), v))


def read_stations(
    path: Path, duplicate_rule: DuplicateRule = "median"
) -> tuple[list[Station], CleaningReport]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return clean_rows(csv.DictReader(fh), duplicate_rule)


def clean_rows(
    rows: Iterable[dict[str, str]], duplicate_rule: DuplicateRule = "median"
) -> tuple[list[Station], CleaningReport]:
    report = CleaningReport()
    groups: dict[int, list[dict[str, str]]] = defaultdict(list)
    seen_exact: set[tuple[str, ...]] = set()

    for raw in rows:
        report.rows_read += 1
        if any(v != _clean(v) for v in raw.values()):
            report.rows_with_stray_spaces += 1
        row = {k: _clean(v) for k, v in raw.items()}
        key = tuple(row.values())
        if key in seen_exact:
            report.exact_duplicate_rows += 1
        seen_exact.add(key)

        state = row["State"].upper()
        if state not in US_STATES:
            report.dropped_non_us[state] += 1
            continue
        try:
            price = float(row["Retail Price"])
        except ValueError:
            report.dropped_bad_price += 1
            continue
        if not MIN_VALID_PRICE <= price <= MAX_VALID_PRICE:
            report.dropped_bad_price += 1
            continue
        try:
            opis_id = int(row["OPIS Truckstop ID"])
        except ValueError:
            report.dropped_bad_id += 1
            continue
        row["State"] = state
        groups[opis_id].append(row)

    pick_price = _PRICE_RULES[duplicate_rule]
    stations: list[Station] = []
    for opis_id, group in sorted(groups.items()):
        prices = [float(r["Retail Price"]) for r in group]
        names = [r["Truckstop Name"] for r in group]
        if len(group) > 1:
            report.duplicate_ids += 1
            if len(set(prices)) > 1:
                report.duplicate_ids_with_different_prices += 1
            if len(set(names)) > 1:
                report.duplicate_ids_with_different_names += 1
        stations.append(
            Station(
                opis_id=opis_id,
                name=_pick_text(names),
                address=_pick_text([r["Address"] for r in group]),
                city=_pick_text([r["City"] for r in group]),
                state=group[0]["State"],
                rack_id=int(group[0]["Rack ID"]),
                price=round(pick_price(prices), 4),
                source_rows=len(group),
            )
        )
    report.stations = len(stations)
    return stations, report
