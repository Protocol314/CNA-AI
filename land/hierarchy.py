"""AO. Structural assignment and attachment histories for a fixed roster.

§19 permissions, parent capacities, replacement exceptions and CP charges
are adjudicated by the caller. Rank and location stay fixed during a history.
Changes to these require a new validated baseline supplied by the host.
"""
from collections import defaultdict
from copy import deepcopy
from itertools import groupby

from .kernel import SIDES, integer, require, token


_LEVELS = ("division", "brigade", "battalion", "company")
_RELATIONS = ("assigned", "attached")
_EVENT = {"time", "unit", "relation", "before", "after"}


def _parent(units, key, relation, parent):
    if parent is None:
        return
    require(token(parent) and parent in units, "AO_PARENT")
    child, superior = units[key], units[parent]
    require(child["side"] == superior["side"], "AO_SIDE")
    # Every edge strictly increases rank, ruling out even mixed-relation cycles.
    require(_LEVELS.index(superior["level"]) < _LEVELS.index(child["level"]), "AO_RANK")
    require(relation != "attached" or child["at"] == superior["at"], "AO_LOCATION")


def validate(units):
    """Validate the two independent direct parent references for each unit."""
    require(type(units) is dict, "AO_ROSTER")
    for key, u in units.items():
        require(token(key) and type(u) is dict and u.get("side") in SIDES
                and u.get("level") in _LEVELS and token(u.get("at"))
                and all(r in u for r in _RELATIONS), "AO_UNIT")
    for key, u in units.items():
        for relation in _RELATIONS:
            _parent(units, key, relation, u[relation])


def descendants(units, key, relation="attached"):
    """Return strict structural descendants, before any §19.46 capacity exemptions."""
    validate(units)
    require(token(key) and key in units and relation in _RELATIONS, "AO_QUERY")
    children = defaultdict(list)
    for uid, unit in units.items():
        parent = unit[relation]
        if parent is not None:
            children[parent].append(uid)
    found, pending = [], [key]
    while pending:
        members = children.get(pending.pop(), ())
        found.extend(members)
        pending.extend(members)
    return sorted(found)


def _time(stamp):
    require(type(stamp) is list and len(stamp) == 4 and all(integer(n, 1) for n in stamp)
            and stamp[0] <= 111 and stamp[1] <= 3, "AO_TIME")
    return tuple(stamp)


def _event_time(event):
    require(type(event) is dict and event.keys() == _EVENT, "AO_EVENT")
    return _time(event["time"])


def snapshot(initial, events, at):
    """Check a complete ordered history and project its inclusive prefix at time at.

    Each timestamp is a single atomic update. All before-values refer to the
    pre-batch state, even when both references on a unit change together.
    A corrupt later batch invalidates the supplied history as a whole.
    """
    validate(initial)
    cutoff = _time(at)
    require(type(events) is list, "AO_HISTORY")
    result = {uid: deepcopy(u) for uid, u in initial.items()}
    previous, current = (), {}
    for stamp, batch in groupby(events, _event_time):
        require(previous < stamp, "AO_ORDER")
        pending = {}
        for event in batch:
            uid, relation = event["unit"], event["relation"]
            require(token(uid) and uid in initial and relation in _RELATIONS, "AO_REFERENCE")
            ref = (uid, relation)
            require(ref not in pending, "AO_DUPLICATE")
            old, new = event["before"], event["after"]
            require((old is None or token(old)) and old == current.get(ref, initial[uid][relation]),
                    "AO_STALE")
            _parent(initial, uid, relation, new)
            require(old != new, "AO_NO_CHANGE")
            pending[ref] = new
        current.update(pending)
        if stamp <= cutoff:
            for (uid, relation), parent in pending.items():
                result[uid][relation] = parent
        previous = stamp
    return result
