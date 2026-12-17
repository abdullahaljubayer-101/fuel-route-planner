import pytest

from routeplanner.stopdata.fuel_csv import clean_rows

HEADER = [
    "OPIS Truckstop ID",
    "Truckstop Name",
    "Address",
    "City",
    "State",
    "Rack ID",
    "Retail Price",
]


def row(*values: str) -> dict[str, str]:
    return dict(zip(HEADER, values, strict=True))


def test_trims_spaces_and_keeps_us_rows_only() -> None:
    stations, report = clean_rows(
        [
            row(
                "7",
                "WOODSHED OF BIG CABIN ",
                "I-44, EXIT 283",
                "Big Cabin      ",
                "OK",
                "307",
                "3.0",
            ),
            row("8", "SOME STOP", "HWY 1", "Calgary", "AB", "1", "4.0"),
        ]
    )
    assert [s.opis_id for s in stations] == [7]
    assert stations[0].name == "WOODSHED OF BIG CABIN"
    assert stations[0].city == "Big Cabin"
    assert report.dropped_non_us == {"AB": 1}
    assert report.rows_with_stray_spaces == 1


@pytest.mark.parametrize(
    ("rule", "expected"),
    [("median", 3.3), ("mean", 3.4), ("min", 3.1), ("max", 3.8), ("first", 3.3), ("last", 3.8)],
)
def test_duplicate_ids_collapse_with_the_chosen_rule(rule: str, expected: float) -> None:
    rows = [
        row("20", "PILOT #1243", "I-8, EXIT 119", "Gila Bend", "AZ", "930", price)
        for price in ("3.3", "3.1", "3.8")
    ]
    stations, report = clean_rows(rows, rule)  # type: ignore[arg-type]
    assert len(stations) == 1
    assert stations[0].price == pytest.approx(expected)
    assert stations[0].source_rows == 3
    assert report.duplicate_ids == 1
    assert report.duplicate_ids_with_different_prices == 1


def test_duplicate_names_keep_the_most_common_then_longest() -> None:
    rows = [
        row("20", "PILOT #1243", "I-8", "Gila Bend", "AZ", "930", "3.9"),
        row("20", "PILOT TRAVEL CENTER #1243", "I-8", "Gila Bend", "AZ", "930", "3.9"),
    ]
    stations, report = clean_rows(rows)
    assert stations[0].name == "PILOT TRAVEL CENTER #1243"
    assert report.exact_duplicate_rows == 0
    assert report.duplicate_ids_with_different_names == 1


def test_exact_duplicates_are_counted() -> None:
    same = row("1", "A", "B", "C", "TX", "1", "3.0")
    _, report = clean_rows([same, dict(same)])
    assert report.exact_duplicate_rows == 1


@pytest.mark.parametrize("price", ["abc", "0", "-1", "99"])
def test_bad_prices_are_dropped(price: str) -> None:
    stations, report = clean_rows([row("1", "A", "B", "C", "TX", "1", price)])
    assert stations == []
    assert report.dropped_bad_price == 1


def test_bad_ids_are_dropped() -> None:
    stations, report = clean_rows([row("x", "A", "B", "C", "TX", "1", "3.0")])
    assert stations == []
    assert report.dropped_bad_id == 1


def test_lower_case_state_is_accepted() -> None:
    stations, _ = clean_rows([row("1", "A", "B", "C", "tx", "1", "3.0")])
    assert stations[0].state == "TX"
