"""The US outline from the Census cartographic boundary file, for the "is it in the USA?" check.

The shapefile is read directly (polygon records only), so no GIS library is needed. The result
is a small JSON file of rings that the app loads at start-up.
"""

import json
import struct
import zipfile
from pathlib import Path

SHAPE_POLYGON = 5


def read_polygon_rings(shp_bytes: bytes) -> list[list[tuple[float, float]]]:
    """All rings of all polygon records in a .shp file, as (lon, lat) lists."""
    rings: list[list[tuple[float, float]]] = []
    offset = 100  # fixed file header
    while offset + 8 <= len(shp_bytes):
        _, words = struct.unpack(">ii", shp_bytes[offset : offset + 8])
        content = shp_bytes[offset + 8 : offset + 8 + 2 * words]
        offset += 8 + 2 * words
        (shape_type,) = struct.unpack("<i", content[:4])
        if shape_type != SHAPE_POLYGON:
            continue
        num_parts, num_points = struct.unpack("<ii", content[36:44])
        parts = list(struct.unpack(f"<{num_parts}i", content[44 : 44 + 4 * num_parts]))
        start = 44 + 4 * num_parts
        coords = struct.unpack(f"<{2 * num_points}d", content[start : start + 16 * num_points])
        points = list(zip(coords[0::2], coords[1::2], strict=True))
        for begin, end in zip(parts, [*parts[1:], num_points], strict=True):
            rings.append(points[begin:end])
    return rings


def build_boundary(nation_zip: Path, out: Path, decimals: int = 4) -> int:
    """Write the rings as JSON ([[[lon, lat], ...], ...]); returns the number of points."""
    with zipfile.ZipFile(nation_zip) as zf:
        member = next(n for n in zf.namelist() if n.endswith(".shp"))
        rings = read_polygon_rings(zf.read(member))
    rounded = [[[round(x, decimals), round(y, decimals)] for x, y in ring] for ring in rings]
    out.write_text(json.dumps(rounded, separators=(",", ":")), encoding="utf-8")
    return sum(len(r) for r in rounded)
