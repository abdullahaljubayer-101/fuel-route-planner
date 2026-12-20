"""Type-ahead search over US places, from the local Census table (no outside call).

The trip form calls this on every keystroke, so it must be fast and must not touch the public
geocoder, whose usage policy forbids autocomplete. Prefix search over sorted names (bisect),
bigger places first.
"""

import bisect
import csv
import re
from dataclasses import dataclass
from functools import cache

from django.conf import settings

from routeplanner.naming import name_keys, normalise, without_leading_title
from routeplanner.us_states import STATE_BY_NAME, US_STATES

MIN_QUERY_LENGTH = 2
_URBAN_PREFIX_RE = re.compile(r"^URBAN ")


@dataclass(frozen=True, slots=True)
class PlaceMatch:
    label: str
    name: str
    state: str
    lat: float
    lon: float
    radius_miles: float


@dataclass(frozen=True, slots=True)
class _Index:
    keys: tuple[str, ...]  # sorted search keys ("DALLAS")
    places: tuple[PlaceMatch, ...]  # the place for each key, same order


@cache
def _index() -> _Index:
    pairs: list[tuple[str, PlaceMatch]] = []
    with settings.PLACES_FILE.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            place = PlaceMatch(
                label=f"{row['name']}, {row['state']}",
                name=row["name"],
                state=row["state"],
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                radius_miles=float(row.get("radius_miles") or 0.0),
            )
            main, aliases = name_keys(row["name"])
            keys = {main, without_leading_title(main), _URBAN_PREFIX_RE.sub("", main), *aliases}
            pairs += [(key, place) for key in keys if key]
    pairs.sort(key=lambda pair: pair[0])
    return _Index(tuple(k for k, _ in pairs), tuple(p for _, p in pairs))


def _split_state(text: str) -> tuple[str, str | None]:
    """'Dallas, TX' -> ('Dallas', 'TX'); 'Dallas TX' -> ('Dallas', 'TX'); 'Dal' -> ('Dal', None)."""
    if "," in text:
        name, state_text = (part.strip() for part in text.rsplit(",", 1))
        state = state_text.upper()
        return name, (state if state else None)
    words = text.split()
    if len(words) > 1 and words[-1].upper() in US_STATES:
        return " ".join(words[:-1]), words[-1].upper()
    return text, None


def _state_matches(state: str, wanted: str) -> bool:
    if state.startswith(wanted):
        return True
    return any(full.startswith(wanted) and code == state for full, code in STATE_BY_NAME.items())


def search_places(query: str, limit: int = 8) -> list[PlaceMatch]:
    """Places whose name starts with the query, exact names first, then bigger places."""
    name_text, state = _split_state(" ".join(query.split()))
    key = normalise(name_text)
    if len(key) < MIN_QUERY_LENGTH:
        return []
    index = _index()
    start = bisect.bisect_left(index.keys, key)
    found: dict[str, tuple[bool, PlaceMatch]] = {}
    for position in range(start, len(index.keys)):
        candidate = index.keys[position]
        if not candidate.startswith(key):
            break
        place = index.places[position]
        if state is not None and not _state_matches(place.state, state):
            continue
        exact = candidate == key
        if place.label not in found or exact:
            found[place.label] = (exact, place)
    ranked = sorted(found.values(), key=lambda item: (not item[0], -item[1].radius_miles))
    return [place for _, place in ranked[:limit]]
