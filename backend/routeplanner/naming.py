"""Normalise US place names so the fuel list's City column can be matched to official lists."""

import re
import unicodedata

# Legal/statistical descriptions the Census appends to place and county subdivision names.
_SUFFIXES = (
    "city and borough", "consolidated government", "metropolitan government",
    "unified government", "metro government", "urban county", "charter township",
    "unorganized territory", "zona urbana", "comunidad", "municipality", "plantation",
    "township", "borough", "village", "location", "precinct", "district", "purchase",
    "corporation", "grant", "gore", "city", "town", "CDP", "CCD",
)  # fmt: skip
# Case-sensitive on purpose: the Census writes these in lower case ("Kansas City city"), so the
# "City" that is part of a real name is never removed.
_SUFFIX_RE = re.compile(r"\s+(?:" + "|".join(re.escape(s) for s in _SUFFIXES) + r")$")
_BALANCE_RE = re.compile(r"\s*\((?:balance|remainder)\)\s*$")

# Common abbreviations in the fuel list, expanded to the official spelling.
_WORD_FIXES = {
    "ST": "SAINT", "STE": "SAINTE", "FT": "FORT", "MT": "MOUNT", "MTN": "MOUNTAIN",
    "PT": "PORT", "N": "NORTH", "S": "SOUTH", "E": "EAST", "W": "WEST", "SPGS": "SPRINGS",
    "SPG": "SPRINGS", "HTS": "HEIGHTS", "JCT": "JUNCTION", "CTR": "CENTER", "VLY": "VALLEY",
    "LK": "LAKE", "PK": "PARK", "CY": "CITY", "BCH": "BEACH",
}  # fmt: skip


def strip_census_suffix(name: str) -> str:
    """'Big Cabin town' -> 'Big Cabin'; 'Indianapolis city (balance)' -> 'Indianapolis'."""
    name = _BALANCE_RE.sub("", name.strip())
    stripped = _SUFFIX_RE.sub("", name, count=1)
    return stripped or name


def normalise(name: str) -> str:
    """Upper case, ASCII, no punctuation, abbreviations expanded, single spaces."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    text = text.upper().replace("&", " AND ")
    text = re.sub(r"[.'`]", "", text)
    text = re.sub(r"[^A-Z0-9]+", " ", text)
    words = [_WORD_FIXES.get(w, w) for w in text.split()]
    # "Mc Kees Rocks" and "McKees Rocks" are the same town: join a lone MC to the next word.
    joined: list[str] = []
    for word in words:
        if joined and joined[-1] == "MC":
            joined[-1] += word
        else:
            joined.append(word)
    return " ".join(joined)


_LEADING_TITLE_RE = re.compile(r"^(?:TOWN|CITY|VILLAGE|BOROUGH) OF ")


def without_leading_title(key: str) -> str:
    """'TOWN OF PECOS' -> 'PECOS'. A few Census places carry the title in their name."""
    return _LEADING_TITLE_RE.sub("", key)


def name_keys(official_name: str) -> tuple[str, set[str]]:
    """The main lookup key for an official name, plus weaker alias keys.

    'Nashville-Davidson metropolitan government (balance)' gives 'NASHVILLE DAVIDSON', with
    aliases 'NASHVILLE' and 'DAVIDSON'. Aliases are only used when no main key matches.
    """
    base = strip_census_suffix(official_name)
    main = normalise(base)
    aliases = {normalise(part) for part in re.split(r"[-/]", base)}
    return main, {a for a in aliases if a and a != main}
