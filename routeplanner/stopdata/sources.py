"""Where the public data comes from, and how it is downloaded (only by `build_stops`)."""

import gzip
import io
import logging
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

GAZETTEER_YEAR = 2025
_GAZ = f"https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{GAZETTEER_YEAR}_Gazetteer"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Every motorway exit node in the US, each followed by the roads it lies on.
JUNCTIONS_QUERY = """[out:json][timeout:1800][maxsize:1073741824];
area["ISO3166-1"="US"][admin_level=2]->.us;
node["highway"="motorway_junction"](area.us)->.j;
foreach.j->.n(
  .n out;
  way(bn.n)["highway"~"^(motorway|trunk|motorway_link)$"];
  out tags;
);"""


@dataclass(frozen=True, slots=True)
class Source:
    filename: str
    url: str
    description: str


PLACES = Source(
    f"{GAZETTEER_YEAR}_Gaz_place_national.zip",
    f"{_GAZ}/{GAZETTEER_YEAR}_Gaz_place_national.zip",
    "US Census Gazetteer: incorporated places and census-designated places",
)
COUSUBS = Source(
    f"{GAZETTEER_YEAR}_Gaz_cousubs_national.zip",
    f"{_GAZ}/{GAZETTEER_YEAR}_Gaz_cousubs_national.zip",
    "US Census Gazetteer: county subdivisions (townships)",
)
STATE_CENTRES = Source(
    "CenPop2020_Mean_ST.txt",
    "https://www2.census.gov/geo/docs/reference/cenpop2020/CenPop2020_Mean_ST.txt",
    "US Census 2020 state centres of population",
)
GNIS = Source(
    "gnis_populated_places.txt.gz",
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/"
    "DomesticNames_National_Text.zip",
    "USGS GNIS populated places (unincorporated communities)",
)
JUNCTIONS = Source(
    "osm_motorway_junctions.json.gz",
    OVERPASS_URL,
    "OpenStreetMap motorway exits via the Overpass API (one query)",
)
US_OUTLINE = Source(
    "cb_2024_us_nation_5m.zip",
    "https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_nation_5m.zip",
    "US Census cartographic boundary: the national outline (1:5,000,000)",
)
ALL_SOURCES = (PLACES, COUSUBS, STATE_CENTRES, GNIS, JUNCTIONS, US_OUTLINE)


def _shrink_gnis(zipped: bytes) -> bytes:
    """Keep only 'Populated Place' rows of the national GNIS file (about 1/10 of it)."""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(zipped)) as zf,
        gzip.open(out, "wt", encoding="utf-8") as dst,
    ):
        member = max(
            (n for n in zf.namelist() if n.lower().endswith(".txt")),
            key=lambda n: zf.getinfo(n).file_size,
        )
        with zf.open(member) as fh:
            lines = io.TextIOWrapper(fh, encoding="utf-8-sig")
            header = next(lines)
            dst.write(header)
            column = [h.strip() for h in header.split("|")].index("feature_class")
            for line in lines:
                fields = line.split("|")
                if len(fields) > column and fields[column] == "Populated Place":
                    dst.write(line)
    return out.getvalue()


def download_all(raw_dir: Path, user_agent: str, *, force: bool = False) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": user_agent}
    timeout = httpx.Timeout(1900.0, connect=30.0)
    with httpx.Client(headers=headers, timeout=timeout, follow_redirects=True) as client:
        for source in ALL_SOURCES:
            target = raw_dir / source.filename
            if target.exists() and not force:
                logger.info("Already have %s", target.name)
                continue
            logger.info("Downloading %s", source.description)
            if source is JUNCTIONS:
                response = client.post(source.url, data={"data": JUNCTIONS_QUERY})
                response.raise_for_status()
                target.write_bytes(gzip.compress(response.content))
                continue
            response = client.get(source.url)
            response.raise_for_status()
            content = _shrink_gnis(response.content) if source is GNIS else response.content
            target.write_bytes(content)
