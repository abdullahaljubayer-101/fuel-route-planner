"""Turn the cleaned fuel list plus the public place data into data/stops.csv."""

import csv
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from routeplanner.naming import strip_census_suffix
from routeplanner.services.geo import haversine_miles
from routeplanner.stopdata import sources
from routeplanner.stopdata.addresses import parse_exit_address
from routeplanner.stopdata.exits import (
    EXIT_UNCERTAINTY_MILES,
    ExitIndex,
    match_exit,
    read_overpass_junctions,
)
from routeplanner.stopdata.fuel_csv import CleaningReport, DuplicateRule, Station, read_stations
from routeplanner.stopdata.places import (
    Place,
    PlaceIndex,
    read_gazetteer,
    read_gnis_populated_places,
)
from routeplanner.us_states import STATE_BY_NAME

Precision = Literal["exit", "place", "cousub", "gnis", "state"]
PRECISIONS: tuple[Precision, ...] = ("exit", "place", "cousub", "gnis", "state")
# Same-named communities further apart than this cannot be told apart without an exit.
AMBIGUOUS_SPREAD_MILES = 15.0
STATE_UNCERTAINTY_MILES = 200.0

STOP_FIELDS = (
    "opis_id", "name", "address", "city", "state", "price", "lat", "lon",
    "precision", "uncertainty_miles",
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class PlacedStop:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    price: float
    lat: float
    lon: float
    precision: Precision
    uncertainty_miles: float


@dataclass(slots=True)
class BuildReport:
    cleaning: CleaningReport
    precision: Counter[str] = field(default_factory=Counter)
    exit_addresses: int = 0
    exit_matched: int = 0
    town_ambiguous: int = 0
    not_placed: int = 0


def read_state_centres(path: Path) -> dict[str, tuple[float, float]]:
    centres = {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            code = STATE_BY_NAME.get(row["STNAME"].strip().upper())
            if code:
                centres[code] = (float(row["LATITUDE"]), float(row["LONGITUDE"]))
    return centres


def _town_location(towns: list[Place]) -> tuple[float, float, float] | None:
    """One location for the matched town(s), or None if they are too far apart to choose."""
    if len(towns) == 1:
        return towns[0].lat, towns[0].lon, towns[0].uncertainty_miles
    if towns[0].tier != "gnis":
        # Two Census entries with one name in one state: the bigger one is the likely match.
        town = max(towns, key=lambda t: t.uncertainty_miles)
        return town.lat, town.lon, town.uncertainty_miles
    lat = sum(t.lat for t in towns) / len(towns)
    lon = sum(t.lon for t in towns) / len(towns)
    spread = max(haversine_miles(lat, lon, t.lat, t.lon) for t in towns)
    if spread > AMBIGUOUS_SPREAD_MILES:
        return None
    return lat, lon, round(max(towns[0].uncertainty_miles, spread), 2)


def place_stops(
    stations: list[Station],
    places: PlaceIndex,
    exits: ExitIndex,
    state_centres: dict[str, tuple[float, float]],
    report: BuildReport,
) -> list[PlacedStop]:
    placed = []
    for station in stations:
        towns = places.lookup(station.city, station.state)
        town = _town_location(towns) if towns else None
        if towns and town is None:
            report.town_ambiguous += 1

        precision: Precision
        address = parse_exit_address(station.address)
        exit_match = None
        if address is not None:
            report.exit_addresses += 1
            exit_match = match_exit(
                exits.candidates(address),
                [(t.lat, t.lon, t.uncertainty_miles) for t in towns],
                station.state,
                places.nearest_state,
            )
        if exit_match is not None:
            report.exit_matched += 1
            lat, lon, uncertainty, precision = (
                exit_match.lat, exit_match.lon, EXIT_UNCERTAINTY_MILES, "exit",
            )  # fmt: skip
        elif town is not None:
            lat, lon, uncertainty = town
            precision = towns[0].tier
        elif station.state in state_centres:
            lat, lon = state_centres[station.state]
            uncertainty, precision = STATE_UNCERTAINTY_MILES, "state"
        else:
            report.not_placed += 1
            continue
        report.precision[precision] += 1
        placed.append(
            PlacedStop(
                opis_id=station.opis_id,
                name=station.name,
                address=station.address,
                city=station.city,
                state=station.state,
                price=station.price,
                lat=round(lat, 6),
                lon=round(lon, 6),
                precision=precision,
                uncertainty_miles=uncertainty,
            )
        )
    return placed


@dataclass(frozen=True, slots=True)
class BuildResult:
    stops: list[PlacedStop]
    census_places: list[Place]
    report: BuildReport


def build(fuel_csv: Path, raw_dir: Path, duplicate_rule: DuplicateRule) -> BuildResult:
    stations, cleaning = read_stations(fuel_csv, duplicate_rule)
    report = BuildReport(cleaning=cleaning)
    census_places = read_gazetteer(raw_dir / sources.PLACES.filename, "place")
    place_list = [
        *census_places,
        *read_gazetteer(raw_dir / sources.COUSUBS.filename, "cousub"),
        *read_gnis_populated_places(raw_dir / sources.GNIS.filename),
    ]
    exits = ExitIndex(read_overpass_junctions(raw_dir / sources.JUNCTIONS.filename))
    centres = read_state_centres(raw_dir / sources.STATE_CENTRES.filename)
    stops = place_stops(stations, PlaceIndex(place_list), exits, centres, report)
    return BuildResult(stops, census_places, report)


def write_places(places: list[Place], path: Path) -> None:
    """US places for the API's local 'City, ST' lookup and place search (one row per name
    and state). `radius_miles` comes from the land area and ranks bigger places first.

    Where one name appears twice in a state, the larger place is kept.
    """
    best: dict[tuple[str, str], Place] = {}
    for place in places:
        key = (strip_census_suffix(place.name), place.state)
        if key not in best or place.uncertainty_miles > best[key].uncertainty_miles:
            best[key] = place
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(("name", "state", "lat", "lon", "radius_miles"))
        for (name, state), place in sorted(best.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            row = (name, state, round(place.lat, 6), round(place.lon, 6), place.uncertainty_miles)
            writer.writerow(row)


def write_stops(stops: list[PlacedStop], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=STOP_FIELDS, lineterminator="\n")
        writer.writeheader()
        for stop in stops:
            writer.writerow(asdict(stop))


def write_report(report: BuildReport, stops: list[PlacedStop], path: Path) -> None:
    data = {
        "cleaning": {
            **{k: v for k, v in asdict(report.cleaning).items() if k != "dropped_non_us"},
            "dropped_non_us": dict(report.cleaning.dropped_non_us),
        },
        "precision": {p: report.precision.get(p, 0) for p in PRECISIONS},
        "exit_addresses": report.exit_addresses,
        "exit_matched": report.exit_matched,
        "town_ambiguous": report.town_ambiguous,
        "not_placed": report.not_placed,
        "uncertainty_miles": uncertainty_summary(stops),
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def uncertainty_summary(stops: list[PlacedStop]) -> dict[str, float]:
    values = sorted(s.uncertainty_miles for s in stops if s.precision != "state")
    if not values:
        return {}
    return {
        "median": values[len(values) // 2],
        "p90": values[math.floor(len(values) * 0.9)],
    }
