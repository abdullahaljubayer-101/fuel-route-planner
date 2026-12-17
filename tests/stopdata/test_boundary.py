import struct
import zipfile
from pathlib import Path

from routeplanner.services.usa import load_rings, point_in_rings
from routeplanner.stopdata.boundary import build_boundary, read_polygon_rings


def shp(rings: list[list[tuple[float, float]]], extra_null_record: bool = True) -> bytes:
    """A minimal .shp file: one polygon record holding all rings (written per the ESRI spec)."""
    points = [p for ring in rings for p in ring]
    parts, total = [], 0
    for ring in rings:
        parts.append(total)
        total += len(ring)
    content = struct.pack("<i4d", 5, 0, 0, 0, 0)
    content += struct.pack("<ii", len(rings), len(points))
    content += struct.pack(f"<{len(parts)}i", *parts)
    content += struct.pack(f"<{2 * len(points)}d", *(c for p in points for c in p))
    records = struct.pack(">ii", 1, len(content) // 2) + content
    if extra_null_record:
        records += struct.pack(">ii", 2, 2) + struct.pack("<i", 0)
    return b"\0" * 100 + records


SQUARE = [(-100.0, 30.0), (-90.0, 30.0), (-90.0, 40.0), (-100.0, 40.0), (-100.0, 30.0)]
HOLE = [(-96.0, 34.0), (-94.0, 34.0), (-94.0, 36.0), (-96.0, 36.0), (-96.0, 34.0)]
ISLAND = [(-80.0, 20.0), (-79.0, 20.0), (-79.0, 21.0), (-80.0, 20.0)]


def test_reads_rings_and_skips_other_shapes() -> None:
    rings = read_polygon_rings(shp([SQUARE, HOLE, ISLAND]))
    assert rings == [SQUARE, HOLE, ISLAND]


def test_build_and_point_in_polygon(tmp_path: Path) -> None:
    zipped = tmp_path / "nation.zip"
    with zipfile.ZipFile(zipped, "w") as zf:
        zf.writestr("cb_us_nation.shp", shp([SQUARE, HOLE, ISLAND]))
        zf.writestr("cb_us_nation.dbf", b"")
    out = tmp_path / "boundary.json"
    assert build_boundary(zipped, out) == 14
    rings = load_rings(out)
    assert point_in_rings(rings, 32.0, -98.0)  # inside the square
    assert not point_in_rings(rings, 35.0, -95.0)  # in the hole
    assert point_in_rings(rings, 20.2, -79.8)  # on the island
    assert not point_in_rings(rings, 45.0, -95.0)  # north of everything
    assert not point_in_rings(rings, 35.0, -85.0)  # inside the bbox band, outside the square
