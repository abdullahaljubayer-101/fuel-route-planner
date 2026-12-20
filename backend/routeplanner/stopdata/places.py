"""Official place lists (Census Gazetteer, USGS GNIS) indexed by state and normalised name."""

import csv
import gzip
import io
import math
import zipfile
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from scipy.spatial import cKDTree

from routeplanner.naming import name_keys, normalise, without_leading_title
from routeplanner.services.geo import unit_vectors
from routeplanner.us_states import STATE_BY_NAME, US_STATES

Tier = Literal["place", "cousub", "gnis"]
TIERS: tuple[Tier, ...] = ("place", "cousub", "gnis")
GNIS_UNCERTAINTY_MILES = 2.0
MIN_UNCERTAINTY_MILES = 0.5


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    state: str
    lat: float
    lon: float
    tier: Tier
    uncertainty_miles: float


def _uncertainty(area_sqmi: float) -> float:
    """Radius of a circle with the place's land area: a fair 'how far off can it be'."""
    return round(max(MIN_UNCERTAINTY_MILES, math.sqrt(max(area_sqmi, 0.0) / math.pi)), 2)


def _gazetteer_rows(zip_path: Path) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(zip_path) as zf:
        member = next(n for n in zf.namelist() if n.lower().endswith(".txt"))
        with zf.open(member) as fh:
            text = io.TextIOWrapper(fh, encoding="utf-8-sig", errors="replace")
            first = text.readline()
            # 2025 files are pipe separated; 2024 and earlier are tab separated.
            delimiter = "|" if "|" in first else "\t"
            header = [h.strip() for h in first.split(delimiter)]
            reader = csv.reader(text, delimiter=delimiter)
            for row in reader:
                yield dict(zip(header, (v.strip() for v in row), strict=False))


def read_gazetteer(zip_path: Path, tier: Tier) -> list[Place]:
    places = []
    for row in _gazetteer_rows(zip_path):
        if row.get("USPS") not in US_STATES:
            continue
        places.append(
            Place(
                name=row["NAME"],
                state=row["USPS"],
                lat=float(row["INTPTLAT"]),
                lon=float(row["INTPTLONG"]),
                tier=tier,
                uncertainty_miles=_uncertainty(float(row["ALAND_SQMI"])),
            )
        )
    return places


def read_gnis_populated_places(path: Path) -> list[Place]:
    """GNIS 'Populated Place' features (pipe separated, as shrunk by the download step)."""
    places = []
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="|")
        for row in reader:
            state = STATE_BY_NAME.get(row["state_name"].upper())
            lat, lon = row.get("prim_lat_dec", ""), row.get("prim_long_dec", "")
            if state is None or not lat or not lon or float(lat) == 0.0:
                continue
            places.append(
                Place(
                    name=row["feature_name"],
                    state=state,
                    lat=float(lat),
                    lon=float(lon),
                    tier="gnis",
                    uncertainty_miles=GNIS_UNCERTAINTY_MILES,
                )
            )
    return places


class PlaceIndex:
    """Finds the official place(s) for a fuel-list 'City, ST', best source first."""

    def __init__(self, places: Iterable[Place]) -> None:
        self._exact: dict[tuple[Tier, str, str], list[Place]] = defaultdict(list)
        self._alias: dict[tuple[Tier, str, str], list[Place]] = defaultdict(list)
        all_places: list[Place] = []
        for place in places:
            all_places.append(place)
            main, aliases = name_keys(place.name)
            for key in {main, without_leading_title(main)}:  # "Town of Pecos" is "Pecos"
                self._exact[(place.tier, place.state, key)].append(place)
            for alias in aliases:
                self._alias[(place.tier, place.state, alias)].append(place)
        self._all = all_places
        self._tree = cKDTree(
            unit_vectors(
                np.array([p.lat for p in all_places]), np.array([p.lon for p in all_places])
            )
        )

    def lookup(self, city: str, state: str) -> list[Place]:
        """All places of the best tier that match; empty if none match."""
        key = normalise(city)  # fuel-list names carry no Census suffix
        for table in (self._exact, self._alias):
            for tier in TIERS:
                found = table.get((tier, state, key))
                if found:
                    return found
        return []

    def nearest_state(self, lat: float, lon: float) -> str:
        """State of the nearest official place: good enough to tell which state a point is in."""
        _, idx = self._tree.query(unit_vectors(np.array([lat]), np.array([lon]))[0])
        return self._all[int(idx)].state
