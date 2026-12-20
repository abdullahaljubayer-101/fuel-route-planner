import pytest
from rest_framework.test import APIClient

from routeplanner.services.place_search import search_places


def labels(query: str, limit: int = 8) -> list[str]:
    return [place.label for place in search_places(query, limit)]


def test_bigger_places_come_first() -> None:
    assert labels("Dallas")[0] == "Dallas, TX"
    assert labels("dal", 3)[0] == "Dallas, TX"
    assert labels("Los Ang")[0] == "Los Angeles, CA"
    assert labels("new york")[0] == "New York, NY"


@pytest.mark.parametrize(
    ("query", "first"),
    [
        ("Portland, ME", "Portland, ME"),
        ("Portland ME", "Portland, ME"),
        ("Portland, Mai", "Portland, ME"),
        ("Springfield, il", "Springfield, IL"),
        ("Nashville", "Nashville-Davidson, TN"),
        ("Honolulu", "Urban Honolulu, HI"),
        ("St. Louis, MO", "St. Louis, MO"),
    ],
)
def test_state_filter_and_aliases(query: str, first: str) -> None:
    assert labels(query)[0] == first


def test_exact_names_beat_longer_ones() -> None:
    # "Dallas" is a prefix of many places; an exact name always comes first.
    assert labels("Austin")[0] == "Austin, TX"
    assert all(label.startswith("Austin") for label in labels("Austin"))


@pytest.mark.parametrize("query", ["", "a", "   ", "zzzz", "Dallas, ZZ"])
def test_nothing_found(query: str) -> None:
    assert labels(query) == []


def test_no_duplicates_and_limit() -> None:
    found = labels("Spring", 20)
    assert len(found) == 20
    assert len(set(found)) == 20


def test_every_label_plans_without_an_outside_call() -> None:
    from routeplanner.services.geocoding import local_lookup

    for query in ("Nashville", "Honolulu", "Dallas", "Pecos", "Augusta, GA"):
        for label in labels(query, 5):
            assert local_lookup(label) is not None, label


def test_endpoint(api: APIClient) -> None:
    response = api.get("/api/v1/places/", {"q": "Dallas, TX", "limit": "2"})
    assert response.status_code == 200
    assert response["Cache-Control"] == "public, max-age=3600"
    body = response.json()
    assert body[0]["label"] == "Dallas, TX"
    assert set(body[0]) == {"label", "name", "state", "lat", "lon", "radius_miles"}
    assert len(body) <= 2


def test_endpoint_checks_input(api: APIClient) -> None:
    assert api.get("/api/v1/places/").status_code == 400
    assert api.get("/api/v1/places/", {"q": "x" * 101}).status_code == 400
    assert api.get("/api/v1/places/", {"q": "Dal", "limit": "99"}).status_code == 400
    assert api.get("/api/v1/places/", {"q": "Dal", "lmit": "2"}).status_code == 400
