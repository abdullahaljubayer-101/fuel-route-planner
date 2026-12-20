"""The fuel stops, loaded once from data/stops.csv and kept in memory as NumPy arrays."""

import csv
import hashlib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from django.conf import settings

from routeplanner.services.geo import BoolArray, FloatArray, unit_vectors

# Precision levels in data/stops.csv, best first. "state" is too rough to plan with.
PLANNABLE_PRECISIONS = frozenset({"exit", "place", "cousub", "gnis"})


@dataclass(frozen=True, slots=True)
class Stop:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    price: float
    lat: float
    lon: float
    precision: str
    uncertainty_miles: float


@dataclass(frozen=True, slots=True)
class StopCatalog:
    stops: tuple[Stop, ...]
    vectors: FloatArray  # (n, 3) unit vectors, for fast distance queries
    uncertainty: FloatArray  # (n,) miles
    plannable: BoolArray  # (n,) True where the location is good enough to plan with

    def __len__(self) -> int:
        return len(self.stops)


def load_catalog(path: Path) -> StopCatalog:
    with path.open(newline="", encoding="utf-8") as fh:
        stops = tuple(
            Stop(
                opis_id=int(row["opis_id"]),
                name=row["name"],
                address=row["address"],
                city=row["city"],
                state=row["state"],
                price=float(row["price"]),
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                precision=row["precision"],
                uncertainty_miles=float(row["uncertainty_miles"]),
            )
            for row in csv.DictReader(fh)
        )
    lat = np.array([s.lat for s in stops], dtype=np.float64)
    lon = np.array([s.lon for s in stops], dtype=np.float64)
    return StopCatalog(
        stops=stops,
        vectors=unit_vectors(lat, lon),
        uncertainty=np.array([s.uncertainty_miles for s in stops], dtype=np.float64),
        plannable=np.array([s.precision in PLANNABLE_PRECISIONS for s in stops], dtype=bool),
    )


@cache
def get_catalog() -> StopCatalog:
    """The process-wide catalog. Loaded at start-up (see apps.py), then reused."""
    return load_catalog(settings.STOPS_FILE)


@cache
def catalog_version() -> str:
    """A short hash of the stop file. Part of every plan id, so new data gives new plans."""
    return hashlib.sha256(settings.STOPS_FILE.read_bytes()).hexdigest()[:12]
