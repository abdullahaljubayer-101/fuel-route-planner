import gzip
import json
from pathlib import Path

import pytest

from routeplanner.stopdata import sources
from routeplanner.stopdata.addresses import parse_exit_address
from routeplanner.stopdata.exits import ExitIndex, _exit_refs, match_exit, read_overpass_junctions
from routeplanner.stopdata.places import (
    Place,
    PlaceIndex,
    read_gazetteer,
    read_gnis_populated_places,
)
from tests.stopdata.conftest import GAZ_HEADER_2024, gaz_line_2024, write_gazetteer


@pytest.fixture
def places(raw_dir: Path) -> PlaceIndex:
    return PlaceIndex(
        [
            *read_gazetteer(raw_dir / sources.PLACES.filename, "place"),
            *read_gazetteer(raw_dir / sources.COUSUBS.filename, "cousub"),
            *read_gnis_populated_places(raw_dir / sources.GNIS.filename),
        ]
    )


@pytest.fixture
def exits(raw_dir: Path) -> ExitIndex:
    return ExitIndex(read_overpass_junctions(raw_dir / sources.JUNCTIONS.filename))


def test_gazetteer_skips_non_states_and_sets_uncertainty(raw_dir: Path) -> None:
    places = read_gazetteer(raw_dir / sources.PLACES.filename, "place")
    assert {p.state for p in places} == {"OK", "AZ", "TX"}
    big_cabin = next(p for p in places if p.name == "Big Cabin town")
    assert big_cabin.uncertainty_miles == 0.62  # sqrt(1.2 / pi)


def test_gnis_skips_unknown_states(raw_dir: Path) -> None:
    names = {p.name for p in read_gnis_populated_places(raw_dir / sources.GNIS.filename)}
    assert names == {"Lost Hills", "Midway"}


def test_lookup_prefers_better_tiers(places: PlaceIndex) -> None:
    assert [p.tier for p in places.lookup("Big Cabin", "OK")] == ["place"]
    assert [p.tier for p in places.lookup("Hampton", "MI")] == ["cousub"]
    assert [p.tier for p in places.lookup("LOST HILLS", "CA")] == ["gnis"]
    assert len(places.lookup("Midway", "GA")) == 2
    assert places.lookup("Big Cabin", "TX") == []


def test_a_leading_title_is_not_part_of_the_name() -> None:
    # The Census calls Pecos, TX "Town of Pecos city"; the fuel list says "Pecos". The place
    # must win over the larger county subdivision called "Pecos CCD".
    index = PlaceIndex(
        [
            Place("Town of Pecos city", "TX", 31.39, -103.52, "place", 3.2),
            Place("Pecos CCD", "TX", 31.47, -103.70, "cousub", 24.2),
        ]
    )
    assert [p.tier for p in index.lookup("Pecos", "TX")] == ["place"]


def test_nearest_state(places: PlaceIndex) -> None:
    assert places.nearest_state(36.6, -95.3) == "OK"


@pytest.mark.parametrize(
    ("ref", "expected"),
    [
        ("283", [("283", "")]),
        ("144B", [("144", "B")]),
        ("1A;1B", [("1", "A"), ("1", "B")]),
        ("x", []),
    ],
)
def test_exit_refs(ref: str, expected: list[tuple[str, str]]) -> None:
    assert _exit_refs(ref) == expected


def test_junctions_keep_roads_and_skip_nodes_on_no_road(raw_dir: Path) -> None:
    nodes = read_overpass_junctions(raw_dir / sources.JUNCTIONS.filename)
    assert len(nodes) == 6
    assert nodes[1].roads == {"I 44", "US 69"}


def test_exit_match_with_town_averages_both_directions(
    exits: ExitIndex, places: PlaceIndex
) -> None:
    address = parse_exit_address("I-44, EXIT 283 & US-69")
    assert address is not None
    match = match_exit(
        exits.candidates(address), [(36.538, -95.222, 0.6)], "OK", places.nearest_state
    )
    assert match is not None
    assert match.nodes == 2
    assert match.lat == pytest.approx(36.55075)


def test_exit_match_rejects_far_town(exits: ExitIndex, places: PlaceIndex) -> None:
    address = parse_exit_address("I-44, EXIT 283")
    assert address is not None
    assert (
        match_exit(exits.candidates(address), [(30.0, -90.0, 1.0)], "OK", places.nearest_state)
        is None
    )


def test_exit_match_without_town_uses_state(exits: ExitIndex, places: PlaceIndex) -> None:
    address = parse_exit_address("I-8, EXIT 119")
    assert address is not None
    match = match_exit(exits.candidates(address), [], "AZ", places.nearest_state)
    assert match is not None
    assert match.nodes == 1
    assert match_exit(exits.candidates(address), [], "TX", places.nearest_state) is None


def test_exit_letter_picks_the_right_ramp(exits: ExitIndex) -> None:
    address = parse_exit_address("I-70, EXIT 12B")
    assert address is not None
    assert [n.exit_letter for n in exits.candidates(address)] == ["B"]


def test_split_interstate_matches_plain_ref(exits: ExitIndex) -> None:
    address = parse_exit_address("I-44E, EXIT 283")
    assert address is not None
    assert len(exits.candidates(address)) == 3


def test_no_candidates_no_match(places: PlaceIndex) -> None:
    assert match_exit([], [(1.0, 1.0, 1.0)], "OK", places.nearest_state) is None


def test_reads_the_older_tab_separated_gazetteer(tmp_path: Path) -> None:
    path = tmp_path / "2024_Gaz_place_national.zip"
    write_gazetteer(path, [gaz_line_2024("OK", "Tulsa city", 197.0, 36.1, -95.9)], GAZ_HEADER_2024)
    (place,) = read_gazetteer(path, "place")
    assert (place.name, place.state, place.lat) == ("Tulsa city", "OK", 36.1)


def test_old_exit_numbers_still_match(tmp_path: Path, places: PlaceIndex) -> None:
    """Massachusetts renumbered I-95: old exit 60 (Salisbury) is now 119, and a new exit 60
    exists 24 miles south. The fuel list uses the old number."""
    salisbury = {"highway": "motorway_junction", "ref": "119", "old_ref": "60"}
    elements = [
        {"type": "node", "id": 1, "lat": 42.835, "lon": -70.885, "tags": salisbury},
        {"type": "way", "id": 10, "tags": {"ref": "I 95"}},
        {"type": "node", "id": 2, "lat": 42.514, "lon": -71.041, "tags": {"ref": "60"}},
        {"type": "way", "id": 11, "tags": {"ref": "I 95"}},
    ]
    path = tmp_path / "junctions.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"elements": elements}, fh)
    exits = ExitIndex(read_overpass_junctions(path))
    address = parse_exit_address("I-95, EXIT 60")
    assert address is not None
    match = match_exit(
        exits.candidates(address), [(42.84, -70.86, 1.4)], "MA", places.nearest_state
    )
    assert match is not None
    assert (match.lat, match.lon) == (42.835, -70.885)


def test_exit_distance_counts_from_the_town_edge(exits: ExitIndex, places: PlaceIndex) -> None:
    address = parse_exit_address("I-44, EXIT 283")
    assert address is not None
    # The exit is about 17.3 miles from this point: too far for a small town, fine for a big one.
    small, big = [(36.30, -95.22, 1.0)], [(36.30, -95.22, 5.0)]
    assert match_exit(exits.candidates(address), small, "OK", places.nearest_state) is None
    assert match_exit(exits.candidates(address), big, "OK", places.nearest_state) is not None
