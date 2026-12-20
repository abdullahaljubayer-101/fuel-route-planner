import httpx
import pytest
import respx
from pytest_django import Settings

from routeplanner.services import outbound
from routeplanner.services.geocoding import (
    LocationNotFoundError,
    OutsideUSAError,
    geocode,
    local_lookup,
    parse_coordinates,
)

SEARCH = "https://nominatim.openstreetmap.org/search"


def nominatim_hit(name: str, lat: float, lon: float, country: str) -> list[dict[str, object]]:
    """Shaped like a real Nominatim jsonv2 answer with addressdetails=1."""
    return [
        {
            "lat": str(lat),
            "lon": str(lon),
            "display_name": name,
            "address": {"country_code": country},
        }
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("36.15,-95.99", (36.15, -95.99)),
        (" 36.15 , -95.99 ", (36.15, -95.99)),
        ("-33.9,151.2", (-33.9, 151.2)),
        ("95,10", None),  # latitude out of range
        ("Tulsa, OK", None),
    ],
)
def test_parse_coordinates(text: str, expected: tuple[float, float] | None) -> None:
    assert parse_coordinates(text) == expected


@pytest.mark.parametrize(
    "text", ["Tulsa, OK", "tulsa, ok", "Tulsa, Oklahoma", "Tulsa, OK, USA", "Tulsa,OK"]
)
def test_local_lookup_city_state(text: str) -> None:
    point = local_lookup(text)
    assert point is not None
    assert (point.label, point.source) == ("Tulsa, OK", "local")
    assert point.lat == pytest.approx(36.13, abs=0.1)


@pytest.mark.parametrize(
    "text",
    ["St. Louis, MO", "Saint Louis, MO", "Ft. Worth, TX", "Mc Kees Rocks, PA", "Pecos, TX"],
)
def test_local_lookup_spelling_variants(text: str) -> None:
    assert local_lookup(text) is not None


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("Nashville, TN", "Nashville-Davidson, TN"),
        ("Augusta, GA", "Augusta-Richmond County, GA"),
        ("Honolulu, HI", "Urban Honolulu, HI"),
        ("Lexington, KY", "Lexington-Fayette, KY"),
        # A real place of that name wins over an alias of a bigger one.
        ("Louisville, KY", "Louisville, KY"),
        ("Augusta, ME", "Augusta, ME"),
    ],
)
def test_local_lookup_consolidated_cities(text: str, label: str) -> None:
    point = local_lookup(text)
    assert point is not None
    assert point.label == label


@pytest.mark.parametrize("text", ["Tulsa", "Tulsa, XX", "Nowhere Special, OK", ", OK"])
def test_local_lookup_misses(text: str) -> None:
    assert local_lookup(text) is None


def test_coordinates_need_no_call() -> None:
    with outbound.tracking() as meta:
        point = geocode("36.15,-95.99")
    assert (point.source, point.lat) == ("coordinates", 36.15)
    assert meta.external_calls == {}


def test_coordinates_outside_usa() -> None:
    with pytest.raises(OutsideUSAError):
        geocode("43.65,-79.38")  # Toronto


@respx.mock
def test_nominatim_used_once_then_cached() -> None:
    route = respx.get(SEARCH).mock(
        return_value=httpx.Response(
            200, json=nominatim_hit("White House, Washington, DC", 38.8976, -77.0365, "us")
        )
    )
    with outbound.tracking() as meta:
        point = geocode("1600 Pennsylvania Ave NW, Washington, DC")
    assert (point.source, point.label) == ("nominatim", "White House, Washington, DC")
    assert meta.external_calls == {"nominatim": 1}
    assert meta.cache == {"geocode": "miss"}
    params = route.calls.last.request.url.params
    assert params["limit"] == "1"
    assert "countrycodes" not in params  # see docs/DECISIONS.md D16

    with outbound.tracking() as meta:
        again = geocode("1600 Pennsylvania Ave NW, Washington, DC")
    assert again == point
    assert meta.external_calls == {}
    assert meta.cache == {"geocode": "hit"}


@respx.mock
def test_nominatim_result_outside_usa() -> None:
    respx.get(SEARCH).mock(
        return_value=httpx.Response(
            200, json=nominatim_hit("Toronto, Ontario, Canada", 43.65, -79.38, "ca")
        )
    )
    for _ in range(2):
        with pytest.raises(OutsideUSAError, match=r"outside the USA \(Toronto, Ontario"):
            geocode("Toronto, Canada")
    assert respx.calls.call_count == 1


@respx.mock
def test_not_found_is_cached_too() -> None:
    route = respx.get(SEARCH).mock(return_value=httpx.Response(200, json=[]))
    for _ in range(2):
        with pytest.raises(LocationNotFoundError):
            geocode("zzzz no such place")
    assert route.call_count == 1


@respx.mock
def test_nominatim_error_status() -> None:
    respx.get(SEARCH).mock(return_value=httpx.Response(429, json={"error": "slow down"}))
    with pytest.raises(outbound.UpstreamError, match="HTTP 429"):
        geocode("Somewhere Unusual")


def test_geocoder_off(settings: Settings) -> None:
    settings.GEOCODER = "none"
    with pytest.raises(LocationNotFoundError, match="geocoder is off"):
        geocode("1600 Pennsylvania Ave NW, Washington, DC")
    assert geocode("Tulsa, OK").source == "local"
