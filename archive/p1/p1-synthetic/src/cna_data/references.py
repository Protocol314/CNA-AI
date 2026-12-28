"""Cross-reference validation for the two synthetic ADR-001 documents."""

from collections.abc import Mapping
from dataclasses import dataclass
import re
from types import MappingProxyType


_ENTITY = re.compile(r"[A-Z][A-Z0-9_]{0,15}")
_CELL = re.compile(r"(?:WEST|EAST)\.[A-Z][A-Z0-9_]{0,15}")
_MAX_ROWS = 1024
_MAX_NEIGHBORS = 64
_MAX_EVENTS = 4096
_MAX_AT = 1_000_000


def _record(value, keys):
    if (type(value) is not dict or len(value) != len(keys)
            or any(type(k) is not str for k in value) or value.keys() != keys):
        raise ValueError("invalid record")


def _array(value, minimum=0, maximum=_MAX_ROWS):
    if type(value) is not list or not minimum <= len(value) <= maximum:
        raise ValueError("invalid array")
    return value


def _identifier(value, pattern):
    if type(value) is not str or not pattern.fullmatch(value):
        raise ValueError("invalid identifier")
    return value


def _resolve(cell, cells, aliases):
    _identifier(cell, _CELL)
    target = aliases.get(cell, cell)
    if target not in cells:
        raise ValueError("unknown cell")
    return target


@dataclass(frozen=True, slots=True)
class ReferenceIndex:
    """Read-only snapshot returned by validate_references."""

    neighbors: Mapping[str, frozenset[str]]
    aliases: Mapping[str, str]
    active: Mapping[str, str]

    def canonical(self, cell: str) -> str:
        return _resolve(cell, self.neighbors, self.aliases)


def _geography(document):
    _record(document, {"cells", "aliases"})
    cells = {}
    for row in _array(document["cells"], 2):
        _record(row, {"id", "neighbors"})
        key = _identifier(row["id"], _CELL)
        if key in cells:
            raise ValueError("duplicate cell")
        cells[key] = _array(row["neighbors"], maximum=_MAX_NEIGHBORS)

    aliases = {}
    for row in _array(document["aliases"]):
        _record(row, {"alias", "target"})
        alias = _identifier(row["alias"], _CELL)
        target = _identifier(row["target"], _CELL)
        if alias in cells or alias in aliases or target not in cells:
            raise ValueError("invalid alias")
        aliases[alias] = target

    neighbors = {}
    for key, edges in cells.items():
        targets = frozenset(_resolve(edge, cells, aliases) for edge in edges)
        if len(targets) != len(edges) or key in targets:
            raise ValueError("duplicate or reflexive edge")
        neighbors[key] = targets

    crossing = False
    for key, targets in neighbors.items():
        for target in targets:
            if key not in neighbors[target]:
                raise ValueError("asymmetric edge")
            if key.partition(".")[0] != target.partition(".")[0]:
                crossing = True
    if not crossing:
        raise ValueError("missing interregional edge")
    return neighbors, aliases


def _hierarchy(entities):
    parents = {}
    for row in _array(entities, 1):
        _record(row, {"id", "parent"})
        key = _identifier(row["id"], _ENTITY)
        if key in parents:
            raise ValueError("duplicate entity")
        parent = row["parent"]
        parents[key] = None if parent is None else _identifier(parent, _ENTITY)

    # Check each chain iteratively, including forward references and disconnected roots.
    checked = set()
    for key in parents:
        path = set()
        while key is not None and key not in checked:
            if key not in parents or key in path:
                raise ValueError("invalid parent chain")
            path.add(key)
            key = parents[key]
        checked.update(path)
    return parents


def _timeline(rows, parents, cells, aliases):
    active = {}
    seen = set()
    previous = 0
    for row in _array(rows, 1, _MAX_EVENTS):
        _record(row, {"at", "event", "entity", "cell"})
        at, kind, cell = row["at"], row["event"], row["cell"]
        key = _identifier(row["entity"], _ENTITY)
        if key not in parents:
            raise ValueError("unknown entity")
        if type(kind) is not str or kind not in ("INITIAL", "ARRIVE", "WITHDRAW", "RETURN"):
            raise ValueError("invalid event")
        if (type(at) is not int or not previous <= at <= _MAX_AT
                or (kind == "INITIAL") != (at == 0)):
            raise ValueError("invalid event time")
        previous = at
        if kind == "WITHDRAW":
            if key not in active or cell is not None:
                raise ValueError("invalid withdrawal")
            del active[key]
            continue
        if kind == "RETURN":
            if key not in seen or key in active:
                raise ValueError("invalid return")
        elif key in seen:
            raise ValueError("duplicate first appearance")
        active[key] = _resolve(cell, cells, aliases)
        seen.add(key)
    if seen != parents.keys():
        raise ValueError("missing first appearance")
    return active


def validate_references(geography: dict, roster: dict) -> ReferenceIndex:
    """Validate decoded records and resolve timeline events in input order."""
    neighbors, aliases = _geography(geography)
    _record(roster, {"entities", "timeline"})
    parents = _hierarchy(roster["entities"])
    active = _timeline(roster["timeline"], parents, neighbors, aliases)
    return ReferenceIndex(
        MappingProxyType(neighbors), MappingProxyType(aliases), MappingProxyType(active)
    )
