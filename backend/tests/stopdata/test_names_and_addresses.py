import pytest

from routeplanner.naming import (
    name_keys,
    normalise,
    strip_census_suffix,
    without_leading_title,
)
from routeplanner.stopdata.addresses import Road, parse_exit_address


@pytest.mark.parametrize(
    ("official", "expected"),
    [
        ("Big Cabin town", "Big Cabin"),
        ("Lost Hills CDP", "Lost Hills"),
        ("Indianapolis city (balance)", "Indianapolis"),
        ("Kansas City city", "Kansas City"),
        ("Boise City city", "Boise City"),
        ("Hampton charter township", "Hampton"),
        ("Town and Country city", "Town and Country"),
    ],
)
def test_strip_census_suffix(official: str, expected: str) -> None:
    assert strip_census_suffix(official) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Ft. Stockton", "FORT STOCKTON"),
        ("St Johns", "SAINT JOHNS"),
        ("N. Little Rock", "NORTH LITTLE ROCK"),
        ("O'Fallon", "OFALLON"),
        ("Cañon City", "CANON CITY"),
        ("  Big   Cabin ", "BIG CABIN"),
        ("Mc Kees Rocks", "MCKEES ROCKS"),
        ("McKees Rocks", "MCKEES ROCKS"),
    ],
)
def test_normalise(raw: str, expected: str) -> None:
    assert normalise(raw) == expected


def test_name_keys_give_hyphen_parts_as_aliases() -> None:
    main, aliases = name_keys("Nashville-Davidson metropolitan government (balance)")
    assert main == "NASHVILLE DAVIDSON"
    assert aliases == {"NASHVILLE", "DAVIDSON"}


def test_without_leading_title() -> None:
    assert without_leading_title(normalise("Town of Pecos")) == "PECOS"
    assert without_leading_title("TOWNSEND") == "TOWNSEND"


@pytest.mark.parametrize(
    ("address", "roads", "number", "letter"),
    [
        ("I-44, EXIT 283 & US-69", [Road("I", "44")], "283", ""),
        ("I-75, EXIT 144-B", [Road("I", "75")], "144", "B"),
        ("I-69 EXIT357", [Road("I", "69")], "357", ""),
        ("I-57 & I-70, EXIT 159", [Road("I", "57"), Road("I", "70")], "159", ""),
        ("I-35, EXIT, 61 & US-69", [Road("I", "35")], "61", ""),
        ("IH-35E, EXIT 1", [Road("I", "35E")], "1", ""),
        ("I-81N, EXIT 2W", [Road("I", "81")], "2", "W"),
        ("US-131, EXIT 120 & SR-46", [Road("US", "131")], "120", ""),
        ("I-20, EXIT 599/SR-281", [Road("I", "20")], "599", ""),
    ],
)
def test_parse_exit_address(address: str, roads: list[Road], number: str, letter: str) -> None:
    parsed = parse_exit_address(address)
    assert parsed is not None
    assert list(parsed.roads) == roads
    assert (parsed.exit_number, parsed.exit_letter) == (number, letter)


@pytest.mark.parametrize(
    "address", ["US-69 & SR-21", "NJ TURNPIKE, EXIT 18", "I-65, RAYMOND EXIT", "123 Main St"]
)
def test_parse_exit_address_needs_a_road_and_an_exit_number(address: str) -> None:
    assert parse_exit_address(address) is None


def test_road_osm_ref() -> None:
    assert Road("I", "44").osm_ref == "I 44"
