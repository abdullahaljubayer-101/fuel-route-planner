"""Tiny versions of the public files, written in the real formats."""

import gzip
import json
import struct
import zipfile
from pathlib import Path

import pytest

from routeplanner.stopdata import sources

GAZ_HEADER = (  # 2025 format: pipe separated
    "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|LSAD|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI"
    "|INTPTLAT|INTPTLONG"
)
GAZ_HEADER_2024 = (  # 2024 and earlier: tab separated, last header padded with spaces
    "USPS	GEOID	ANSICODE	NAME	LSAD	FUNCSTAT	ALAND	AWATER	ALAND_SQMI	AWATER_SQMI"
    "	INTPTLAT	INTPTLONG" + " " * 40
)


def gaz_line(state: str, name: str, area: float, lat: float, lon: float) -> str:
    return f"{state}|0|0|0|{name}|25|A|0|0|{area}|0|{lat}|{lon}"


def gaz_line_2024(state: str, name: str, area: float, lat: float, lon: float) -> str:
    return f"{state}\t0\t0\t{name}\t25\tA\t0\t0\t{area}\t0\t{lat}\t{lon}   "


def write_gazetteer(path: Path, lines: list[str], header: str = GAZ_HEADER) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(path.stem + ".txt", "\n".join([header, *lines]) + "\n")


GNIS_HEADER = "|".join(
    [
        "feature_id", "feature_name", "feature_class", "state_name", "state_numeric",
        "county_name", "county_numeric", "map_name", "date_created", "date_edited", "bgn_type",
        "bgn_authority", "bgn_date", "prim_lat_dms", "prim_long_dms", "prim_lat_dec",
        "prim_long_dec", "source_lat_dms", "source_long_dms", "source_lat_dec", "source_long_dec",
    ]
)  # fmt: skip


def gnis_line(name: str, state_name: str, lat: float, lon: float) -> str:
    return f"1|{name}|Populated Place|{state_name}|01|X|001|X||||||||{lat}|{lon}||||"


def junction(
    node_id: int, ref: str, lat: float, lon: float, *roads: str
) -> list[dict[str, object]]:
    out: list[dict[str, object]] = [
        {
            "type": "node",
            "id": node_id,
            "lat": lat,
            "lon": lon,
            "tags": {"highway": "motorway_junction", "ref": ref},
        }
    ]
    out += [
        {"type": "way", "id": node_id * 10 + i, "tags": {"highway": "motorway", "ref": r}}
        for i, r in enumerate(roads)
    ]
    return out


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    raw = tmp_path / "raw"
    raw.mkdir()
    write_gazetteer(
        raw / sources.PLACES.filename,
        [
            gaz_line("OK", "Big Cabin town", 1.2, 36.538, -95.222),
            gaz_line("AZ", "Gila Bend town", 50.0, 32.955, -112.718),
            gaz_line("TX", "Kansas City city", 300.0, 31.0, -97.0),
            gaz_line("PR", "San Juan zona urbana", 30.0, 18.4, -66.0),
        ],
    )
    write_gazetteer(
        raw / sources.COUSUBS.filename,
        [gaz_line("MI", "Hampton charter township", 36.0, 43.59, -83.83)],
    )
    with gzip.open(raw / sources.GNIS.filename, "wt", encoding="utf-8") as fh:
        fh.write(
            "\n".join(
                [
                    GNIS_HEADER,
                    gnis_line("Lost Hills", "California", 35.616, -119.694),
                    gnis_line("Midway", "Georgia", 31.80, -81.43),
                    gnis_line("Midway", "Georgia", 34.20, -84.90),
                    gnis_line("Nowhere", "Atlantis", 1.0, 1.0),
                ]
            )
            + "\n"
        )
    elements = [
        *junction(1, "283", 36.5505, -95.2210, "I 44"),
        *junction(2, "283", 36.5510, -95.2195, "I 44;US 69"),
        *junction(3, "283", 38.90, -94.60, "I 44"),  # same exit number, another state
        *junction(4, "119", 32.9600, -112.7300, "I 8"),
        *junction(5, "12A", 40.0, -80.0, "I 70"),
        *junction(6, "12B", 40.01, -80.0, "I 70"),
        {"type": "node", "id": 7, "lat": 0, "lon": 0, "tags": {"ref": "1"}},  # on no road
    ]
    with gzip.open(raw / sources.JUNCTIONS.filename, "wt", encoding="utf-8") as fh:
        json.dump({"elements": elements}, fh)
    (raw / sources.STATE_CENTRES.filename).write_text(
        "STATEFP,STNAME,POPULATION,LATITUDE,LONGITUDE\n"
        "40,Oklahoma,1,35.59,-96.83\n06,California,1,35.46,-119.35\n"
        "13,Georgia,1,33.33,-84.08\n26,Michigan,1,43.21,-84.69\n"
        "48,Texas,1,30.94,-97.39\n42,Pennsylvania,1,40.68,-77.11\n",
        encoding="utf-8",
    )
    with zipfile.ZipFile(raw / sources.US_OUTLINE.filename, "w") as zf:
        zf.writestr("cb_2024_us_nation_5m.shp", square_shapefile())
    return raw


def square_shapefile() -> bytes:
    """A .shp file with one square polygon (ESRI layout: 100-byte header, then records)."""
    ring = [(-100.0, 30.0), (-90.0, 30.0), (-90.0, 40.0), (-100.0, 40.0), (-100.0, 30.0)]
    content = struct.pack("<i4d", 5, 0, 0, 0, 0) + struct.pack("<iii", 1, len(ring), 0)
    content += struct.pack(f"<{2 * len(ring)}d", *(c for p in ring for c in p))
    return b"\0" * 100 + struct.pack(">ii", 1, len(content) // 2) + content
