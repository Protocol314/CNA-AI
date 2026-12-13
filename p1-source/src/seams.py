"""D02 same-row sample geometry. Edges carry no movement permissions."""

from collections.abc import Mapping
from dataclasses import dataclass
import re
from types import MappingProxyType


_SHEETS = "ABCDE"
_STRIDE = 33
_LIMIT = len(_SHEETS) * 99 * (_STRIDE + 1)
_KEY = re.compile(r"[A-E](?:0[1-9]|[1-9][0-9])(?:0[1-9]|[12][0-9]|3[0-4])")
_NUMBER = re.compile(r"[0-9]{4}")


@dataclass(frozen=True, slots=True)
class SeamGraph:
    """Only confirmed aliases resolve. Candidates remain blocked."""

    neighbors: Mapping[str, frozenset[str]]
    aliases: Mapping[str, str]
    candidates: Mapping[str, str]
    blocked: frozenset[str]

    def canonical(self, key: str) -> str:
        if type(key) is not str or not _KEY.fullmatch(key):
            raise ValueError("invalid position")
        representative = self.aliases.get(key, key)
        if representative not in self.neighbors:
            raise ValueError("unconfirmed position")
        return representative


def _validate(key, sample):
    if type(key) is not str or not _KEY.fullmatch(key):
        raise ValueError("invalid position")
    if (type(sample) is not tuple or len(sample) != 3
            or any(type(item) is not str for item in sample)):
        raise ValueError("invalid sample")
    number, closure, surface = sample
    if ((number != "NONE" and not _NUMBER.fullmatch(number))
            or closure not in ("OPEN", "CLOSED")
            or surface not in ("LAND", "SEA", "MIXED", "UNKNOWN")):
        raise ValueError("invalid field")


def _east_first(key: str) -> str:
    return _SHEETS[_SHEETS.index(key[0]) + 1] + key[1:3] + "01"


def build_seams(cells: dict[str, tuple[str, str, str]]) -> SeamGraph:
    """Build a detached snapshot from agreed observations, preserving uncertainty.

    A missing sample gives no additional evidence. An explicit partial or
    conflicting sample at the same position prevents automatic resolution.
    """
    if type(cells) is not dict or not 0 < len(cells) <= _LIMIT:
        raise ValueError("invalid sample collection")

    land, sea = set(), set()
    for key, sample in cells.items():
        _validate(key, sample)
        number, closure, surface = sample
        if number == key[1:] and closure == "CLOSED":
            if surface == "LAND":
                land.add(key)
            elif surface == "SEA":
                sea.add(key)

    # Only 34/01 on successive sheets can occupy the same row and column.
    aliases, candidates = {}, {}
    for west in cells:
        if west[3:] != "34" or west[0] == "E":
            continue
        east = _east_first(west)
        if east not in cells:
            continue
        if west in land and east in land:
            aliases[east] = west
        elif west in land and cells[east] == (east[1:], "OPEN", "LAND"):
            candidates[east] = west
        else:
            land.discard(west)
            land.discard(east)
            # A closed disputed pair must not survive under two different IDs.
            # A numbered sea cell facing an unnumbered half remains a location.
            if cells[west][1] == cells[east][1] == "CLOSED":
                sea.discard(west)
                sea.discard(east)

    # Normalize the endpoints of observed edges only. Global x alone would
    # bridge 34 to 02 even when the intervening 01 sample is open or absent.
    edges = {k: set() for k in cells if (k in land or k in sea) and k not in aliases}

    def connect(a, b):
        if b in land:
            left, right = aliases.get(a, a), aliases.get(b, b)
            edges[left].add(right)
            edges[right].add(left)

    for key in cells:
        if key not in land:
            continue
        col = int(key[3:])
        if col <= _STRIDE:
            connect(key, f"{key[:3]}{col + 1:02}")
        if col == _STRIDE and key[0] != "E":
            connect(key, _east_first(key))
    neighbors = {key: frozenset(values) for key, values in edges.items()}
    blocked = frozenset(cells.keys() - neighbors.keys() - aliases.keys())
    return SeamGraph(MappingProxyType(neighbors), MappingProxyType(aliases),
                     MappingProxyType(candidates), blocked)
