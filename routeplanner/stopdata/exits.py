"""Motorway exits from OpenStreetMap, and matching a fuel-list address to one of them."""

import gzip
import json
import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from routeplanner.services.geo import haversine_miles
from routeplanner.stopdata.addresses import ExitAddress

# A stop's mailing town is rarely further than this from its exit, counted from the edge of
# the town (its centre less its radius). Further away, the exit number is more likely a
# renumbered or different exit than a real match, and the town is used instead.
MAX_EXIT_TO_TOWN_MILES = 15.0
# Exit nodes for both directions of one exit sit close together; they are averaged.
SAME_EXIT_CLUSTER_MILES = 2.0
EXIT_UNCERTAINTY_MILES = 0.5

_EXIT_REF_RE = re.compile(r"^\s*(\d{1,3})\s*-?\s*([A-Z]?)", re.IGNORECASE)
_ROAD_REF_RE = re.compile(r"^(I|US)[\s-]*(\d{1,3}[A-Z]?)$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ExitNode:
    exit_number: str
    exit_letter: str
    roads: frozenset[str]  # e.g. {"I 44", "US 69"}
    lat: float
    lon: float


def _road_refs(ref_tag: str) -> set[str]:
    refs = set()
    for part in ref_tag.split(";"):
        match = _ROAD_REF_RE.match(part.strip())
        if match:
            refs.add(f"{match.group(1).upper()} {match.group(2).upper()}")
    return refs


def _exit_refs(ref_tag: str) -> list[tuple[str, str]]:
    """'283' -> [('283','')]; '144B' -> [('144','B')]; '1A;1B' -> both."""
    out = []
    for part in re.split(r"[;/,]", ref_tag):
        match = _EXIT_REF_RE.match(part)
        if match:
            out.append((str(int(match.group(1))), match.group(2).upper()))
    return out


def read_overpass_junctions(path: Path) -> list[ExitNode]:
    """Parse the Overpass output: each junction node is followed by the roads it lies on."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:
        elements = json.load(fh)["elements"]

    nodes: list[ExitNode] = []
    current: dict[str, object] | None = None
    roads: set[str] = set()

    def flush() -> None:
        if current is None or not roads:
            return
        tags = current.get("tags", {})
        assert isinstance(tags, dict)
        # Several states renumbered their exits to match mileposts; OSM keeps the earlier
        # number in old_ref, and the fuel list often still uses it.
        refs = {*_exit_refs(str(tags.get("ref", ""))), *_exit_refs(str(tags.get("old_ref", "")))}
        for number, letter in sorted(refs):
            nodes.append(
                ExitNode(
                    number, letter, frozenset(roads), float(str(current["lat"])),
                    float(str(current["lon"])),
                )
            )  # fmt: skip

    for element in elements:
        if element["type"] == "node":
            flush()
            current, roads = element, set()
        elif element["type"] == "way":
            roads |= _road_refs(str(element.get("tags", {}).get("ref", "")))
    flush()
    return nodes


class ExitIndex:
    def __init__(self, nodes: Sequence[ExitNode]) -> None:
        self._by_key: dict[tuple[str, str], list[ExitNode]] = defaultdict(list)
        for node in nodes:
            for road in node.roads:
                self._by_key[(road, node.exit_number)].append(node)

    def candidates(self, address: ExitAddress) -> list[ExitNode]:
        found: list[ExitNode] = []
        for road in address.roads:
            refs = {road.osm_ref}
            if road.number[-1].isalpha():  # "I 35E" may be tagged "I 35" and vice versa
                refs.add(f"{road.system} {road.number[:-1]}")
            for ref in refs:
                found.extend(self._by_key.get((ref, address.exit_number), []))
        if address.exit_letter:
            lettered = [n for n in found if n.exit_letter == address.exit_letter]
            found = lettered or found
        return list(dict.fromkeys(found))


@dataclass(frozen=True, slots=True)
class ExitMatch:
    lat: float
    lon: float
    nodes: int


def _cluster(seed: ExitNode, nodes: Sequence[ExitNode]) -> ExitMatch:
    near = [
        n
        for n in nodes
        if haversine_miles(seed.lat, seed.lon, n.lat, n.lon) <= SAME_EXIT_CLUSTER_MILES
    ]
    return ExitMatch(
        lat=sum(n.lat for n in near) / len(near),
        lon=sum(n.lon for n in near) / len(near),
        nodes=len(near),
    )  # fmt: skip


def match_exit(
    candidates: Sequence[ExitNode],
    towns: Sequence[tuple[float, float, float]],
    state: str,
    state_of: Callable[[float, float], str],
) -> ExitMatch | None:
    """Pick the exit node that belongs to this stop.

    With a known town (lat, lon, radius): the candidate nearest to the town's edge, if within
    MAX_EXIT_TO_TOWN_MILES of it.
    Without one: the candidates in the right state, but only if they are all one exit.
    """
    if not candidates:
        return None
    if towns:

        def from_town(node: ExitNode) -> float:
            return min(haversine_miles(node.lat, node.lon, lat, lon) - r for lat, lon, r in towns)

        best = min(candidates, key=from_town)
        return _cluster(best, candidates) if from_town(best) <= MAX_EXIT_TO_TOWN_MILES else None
    in_state = [n for n in candidates if state_of(n.lat, n.lon) == state]
    if not in_state:
        return None
    match = _cluster(in_state[0], in_state)
    return match if match.nodes == len(in_state) else None
