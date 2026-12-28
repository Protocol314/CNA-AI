"""Independent P2-X replay of split retreat orders and live arrivals.

The host supplies the certified board, supply endpoints and outstanding
targets. Validate the whole defending stack before casualties. Charge only
surviving movers after the host removes casualties and their incident links.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction

import check_move_v
from check_pool_p import _input, _token
from custody import check


def _orders(plan, cells):
    check(type(plan) is list and 1 <= len(plan) <= 4, "X_ROUTE_COUNT")
    paths = {}
    for row in plan:
        check(type(row) is list and len(row) == 2, "X_ROUTE_ROW")
        key, path = row
        check(_token(key) and key not in paths and type(path) is list and len(path) <= 3
              and all(_token(at) and at in cells for at in path)
              and len(path) == len(set(path)), "X_ROUTE_PATH")
        paths[key] = path
    check(list(paths) == sorted(paths), "X_ROUTE_ORDER")
    return paths


def _layers(layout, graph, origin, target, distance, sinks, locked, paths):
    """Count eligible prefixes by depth, before occupancy and control checks."""
    for cells in (sinks, locked):
        check(type(cells) in (tuple, list) and len(cells) <= len(graph)
              and all(_token(h) and h in graph and h not in (origin, target) for h in cells)
              and len(cells) == len(set(cells)), "X_ROUTE_ENDPOINT")
    check(sinks and type(distance) is int and 1 <= distance <= 3, "X_ROUTE_DISTANCE")
    coords = {h: (x, y) for h, x, y in layout}

    def apart(a, b):
        x, y = coords[a]
        p, q = coords[b]
        return (abs(x-p) + abs(y-q) + abs(x+y-p-q)) // 2

    nearest = min(apart(target, h) for h in sinks)
    goals = [h for h in sinks if apart(target, h) == nearest]
    levels = [Counter({target: 1})]
    total = 1  # Remaining in the target hex is an explicit choice.
    for depth in range(1, min(distance, nearest) + 1):
        arrivals = Counter()
        for source, count in levels[-1].items():
            for dest in graph[source]:
                if (dest not in locked and apart(origin, dest) == depth + 1
                        and any(apart(dest, h) == nearest - depth for h in goals)):
                    arrivals[dest] += count
        total += sum(arrivals.values())
        levels.append(arrivals)
    check(total ** len(paths) <= 4096, "UNRESOLVED_RETREAT_LIMIT")
    for path in paths.values():
        check(len(path) < len(levels) and all(h in levels[i] for i, h in enumerate(path, 1)),
              "X_ROUTE_DIRECTION")


def _walk(s, rules, paths, snapshot, *, charge):
    """Test cover before each tick, then measure capacity after all arrivals."""
    graph, stacks, projecting = snapshot
    out = deepcopy(s)
    live = out["units"]
    movers = {k for k, path in paths.items() if path}
    if not movers:
        return out
    cost = Fraction(rules["terrain"]["clear"][0]) if charge else Fraction()
    check(not charge or (cost > 0 and cost.denominator == 1), "UNRESOLVED_CLEAR_COST")
    for i in range(max(map(len, paths.values()))):
        for key, path in paths.items():
            if i >= len(path):
                continue
            u, dest = live[key], path[i]
            check(dest in graph[u["at"]], "X_ROUTE_STEP")
            if dest in stacks:
                check(stacks[dest][0]["side"] == u["side"], "X_ROUTE_OCCUPIED")
            else:
                check(projecting.isdisjoint(graph[dest]), "X_ROUTE_ZOC")
            u["at"] = dest
            if charge:
                paid = int(u["spent"])
                excess = max(0, cost.numerator - max(0, u["cpa"] - paid))
                u.update(spent=str(paid + cost.numerator), cohesion=u["cohesion"] - excess)
                if key in out["guards"]:
                    out["guards"][key]["assigned"] = False
        # Only defenders move. Hostile projection remains fixed within a walk.
        stacks = check_move_v._stacks(out, graph, rules)
    for kind in ("engaged", "contact"):
        out[kind] = [pair for pair in out[kind] if movers.isdisjoint(pair)]
    return out


@_input
def validate(s, q, rules, actor, attacker, target, distance, sinks, plan, locked=()):
    """Reject illegal pre-loss orders without charging or mutating the state."""
    check(type(actor) is str and actor in ("AX", "CW") and _token(attacker) and _token(target),
          "X_ROUTE_COMMAND")
    side = "CW" if actor == "AX" else "AX"
    snapshot = check_move_v._snapshot(s, q, rules, side)
    graph, stacks, _ = snapshot
    units = s["units"]
    origin = units[attacker]["at"]
    check(units[attacker]["side"] == actor and attacker not in s["guards"]
          and target in graph[origin] and target in stacks and stacks[target][0]["side"] == side,
          "X_ROUTE_PARTIES")
    paths = _orders(plan, graph)
    check(paths.keys() == {k for k, u in units.items() if u["at"] == target}, "X_ROUTE_ROSTER")
    _layers(q["state"]["layout"], graph, origin, target, distance, sinks, locked, paths)
    _walk(s, rules, paths, snapshot, charge=False)


@_input
def travel(s, q, rules, plan):
    """Apply validated orders to the surviving roster, rechecking every entry."""
    units = s["units"]
    cells = {h for h, _, _ in q["state"]["layout"]}
    paths = {k: v for k, v in _orders(plan, cells).items() if k in units}
    if not paths:
        return deepcopy(s)
    first = units[next(iter(paths))]
    target = first["at"]
    check(paths.keys() == {k for k, u in units.items() if u["at"] == target}
          and all(target not in path for path in paths.values()), "X_ROUTE_SURVIVORS")
    snapshot = check_move_v._snapshot(s, q, rules, first["side"])
    return _walk(s, rules, paths, snapshot, charge=True)
