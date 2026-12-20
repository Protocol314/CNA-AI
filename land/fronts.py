"""AL. Partition a sealed bilateral assignment into non-overlapping fronts.

The host supplies eligible counters and currently passable combat adjacency.
Declarations, mandatory targets, ammunition, timing and effects are upstream.
A withheld attacking point stays with the origin and is never copied into
multiple target pools. All defenders retain their original identity.
"""
from collections import Counter, defaultdict
from itertools import combinations

from .kernel import SIDES, canonical, integer, require, token


def _geometry(units, active, edges):
    require(active in SIDES and type(units) is dict and type(edges) is list, "AL_PROFILE")
    occupied, defenders = {}, defaultdict(list)
    for uid, u in units.items():
        require(token(uid) and len(canonical(uid)) <= 96 and type(u) is dict
                and u.get("side") in SIDES and token(u.get("origin"))
                and u.get("role") in ("line", "armor", "front")
                and type(u.get("pinned")) is bool and type(u.get("arrived")) is bool
                and all(integer(u.get(k)) for k in ("gun", "anti", "close", "armor", "steps"))
                and u["steps"] > 0, "AL_UNIT")
        require(bool(u["gun"]) == (u["role"] == "front")
                and bool(u["armor"]) == (u["role"] == "armor")
                and (not u["arrived"] or u["side"] != active and not u["gun"]),
                "UNRESOLVED_AL_CLASS")
        here = u["origin"]
        require(occupied.setdefault(here, u["side"]) == u["side"], "AL_OCCUPANCY")
        if u["side"] != active:
            defenders[here].append(uid)
    adjacent = defaultdict(set)
    for edge in edges:
        require(type(edge) is list and len(edge) == 2 and all(token(v) for v in edge),
                "AL_EDGE")
        a, b = edge
        require(a != b and b not in adjacent[a], "AL_DUPLICATE_EDGE")
        adjacent[a].add(b)
        adjacent[b].add(a)
    return adjacent, defenders


def partition(units, active, edges, shares):
    """Return {target: {unit: [anti, close, withheld]}} without modifying input.

    An omitted defensive order withholds the entire defending counter. Rows
    in shares must allocate at least one point, once per (unit, target).
    The caller can recover an attacker's unassigned balance by subtracting
    its allocations across all fronts from the original step count.
    """
    adjacent, defenders = _geometry(units, active, edges)
    require(type(shares) is list and shares, "AL_SHARES")
    used, fans, assigned = Counter(), defaultdict(list), defaultdict(dict)
    covered = set()
    for row in shares:
        require(type(row) is list and len(row) == 4, "AL_SHARE")
        uid, target, anti, close = row
        require(token(uid) and uid in units and token(target) and target in defenders
                and integer(anti) and integer(close) and anti + close > 0, "AL_SHARE")
        u = units[uid]
        require(uid not in assigned[target], "AL_DUPLICATE_SHARE")
        require(not u["pinned"] and not u["arrived"], "AL_UNAVAILABLE")
        require((not anti or u["anti"]) and (not close or u["close"]), "AL_RATING")
        used[uid] += anti + close
        require(used[uid] <= u["steps"], "AL_STEPS")
        if u["side"] == active:
            require(target in adjacent[u["origin"]], "AL_ATTACK_EDGE")
            if close:
                covered.add(target)
                fans[uid].append(target)
            assigned[target][uid] = [anti, close, 0]
        else:
            require(target == u["origin"], "AL_DEFENSE_HEX")
            assigned[target][uid] = [anti, close, u["steps"] - used[uid]]
    require(set(assigned) == covered, "AL_MISSING_CLOSE")
    for targets in fans.values():
        require(all(b in adjacent[a] for a, b in combinations(targets, 2)), "AL_CLOSE_FAN")
    result = {}
    for target in sorted(covered):
        pool = assigned[target]
        for uid in defenders[target]:
            pool.setdefault(uid, [0, 0, units[uid]["steps"]])
        result[target] = dict(sorted(pool.items()))
    return result
