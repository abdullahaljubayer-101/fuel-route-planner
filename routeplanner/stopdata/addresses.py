"""Pull the highway(s) and exit number out of addresses like "I-44, EXIT 283 & US-69"."""

import re
from dataclasses import dataclass

# Interstates ("I-44", "IH-35", "I-35E") and US highways ("US-131"). State routes are left out:
# their numbering in OpenStreetMap differs from state to state.
_ROAD_RE = re.compile(r"\b(I|IH|US)\s*-?\s*(\d{1,3})([A-Z]?)\b", re.IGNORECASE)
_EXIT_RE = re.compile(r"\bEXIT\s*#?\s*,?\s*(\d{1,3})\s*-?\s*([A-Z])?(?![A-Z0-9])", re.IGNORECASE)
_SPLIT_SUFFIXES = {"E", "W", "C"}  # real split routes such as I-35E; "81N" means northbound


@dataclass(frozen=True, slots=True)
class Road:
    system: str  # "I" or "US"
    number: str  # digits, plus a split suffix when it is part of the name ("35E")

    @property
    def osm_ref(self) -> str:
        return f"{self.system} {self.number}"


@dataclass(frozen=True, slots=True)
class ExitAddress:
    roads: tuple[Road, ...]  # roads named before "EXIT", most likely the one the exit is on
    exit_number: str  # digits only, e.g. "283"
    exit_letter: str  # "" or one letter, e.g. "B" for "EXIT 144-B"


def _roads(text: str) -> tuple[Road, ...]:
    found: dict[Road, None] = {}
    for system, number, suffix in _ROAD_RE.findall(text):
        sys_code = "US" if system.upper() == "US" else "I"
        suffix = suffix.upper() if suffix.upper() in _SPLIT_SUFFIXES else ""
        found[Road(sys_code, str(int(number)) + suffix)] = None
    return tuple(found)


def parse_exit_address(address: str) -> ExitAddress | None:
    """Return the road(s) and exit, or None if the address does not name both."""
    exit_match = _EXIT_RE.search(address)
    if exit_match is None:
        return None
    roads = _roads(address[: exit_match.start()]) or _roads(address)
    if not roads:
        return None
    return ExitAddress(
        roads=roads,
        exit_number=str(int(exit_match.group(1))),
        exit_letter=(exit_match.group(2) or "").upper(),
    )
