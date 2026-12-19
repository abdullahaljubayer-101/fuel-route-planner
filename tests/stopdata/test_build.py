import csv
import json
from pathlib import Path

from django.core.management import call_command

FUEL_CSV = """OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price
7,WOODSHED OF BIG CABIN,"I-44, EXIT 283 & US-69",Big Cabin,OK,307,3.00733333
20,PILOT #1243,"I-8, EXIT 119 & SR-85",Gila Bend,AZ,930,3.899
20,PILOT TRAVEL CENTER #1243,"I-8, EXIT 119 & SR-85",Gila Bend,AZ,930,3.799
30,TOWNSHIP STOP,US-23,Hampton,MI,1,3.5
40,FARM STOP,SR-46,Lost Hills,CA,1,4.5
50,AMBIGUOUS,SR-1,Midway,GA,1,3.2
60,MYSTERY,SR-1,Atlantis Town,PA,1,3.2
70,NO STATE CENTRE,SR-1,Atlantis Town,NV,1,3.2
80,EXIT ONLY,"I-8, EXIT 119",Not A Town,AZ,1,3.6
90,CANADA,HWY 1,Calgary,AB,1,4.0
"""


def test_build_stops_command(raw_dir: Path, tmp_path: Path) -> None:
    fuel = tmp_path / "fuel.csv"
    fuel.write_text(FUEL_CSV, encoding="utf-8")
    out, report_path = tmp_path / "stops.csv", tmp_path / "report.json"
    places, outline = tmp_path / "places.csv", tmp_path / "boundary.json"
    call_command(
        "build_stops", "--skip-download", f"--fuel-csv={fuel}", f"--raw-dir={raw_dir}",
        f"--out={out}", f"--report={report_path}", f"--places-out={places}",
        f"--boundary-out={outline}",
    )  # fmt: skip
    assert json.loads(outline.read_text())[0][0] == [-100.0, 30.0]
    lines = places.read_text().splitlines()
    assert lines[0] == "name,state,lat,lon,radius_miles"
    assert [line.rsplit(",", 1)[0] for line in lines[1:]] == [
        "Gila Bend,AZ,32.955,-112.718",
        "Big Cabin,OK,36.538,-95.222",
        "Kansas City,TX,31.0,-97.0",
    ]
    assert all(float(line.rsplit(",", 1)[1]) >= 0.5 for line in lines[1:])  # from land area

    with out.open() as fh:
        stops = {int(r["opis_id"]): r for r in csv.DictReader(fh)}
    assert {k: v["precision"] for k, v in stops.items()} == {
        7: "exit", 20: "exit", 30: "cousub", 40: "gnis", 50: "state", 60: "state", 80: "exit",
    }  # fmt: skip
    assert float(stops[20]["price"]) == 3.849  # median of 3.899 and 3.799
    assert stops[20]["name"] == "PILOT TRAVEL CENTER #1243"

    report = json.loads(report_path.read_text())
    assert report["precision"] == {"exit": 3, "place": 0, "cousub": 1, "gnis": 1, "state": 2}
    assert report["not_placed"] == 1
    assert report["town_ambiguous"] == 1
    assert report["exit_addresses"] == 3
    assert report["cleaning"]["dropped_non_us"] == {"AB": 1}
